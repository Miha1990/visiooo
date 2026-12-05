"""One customer's complete release scenario across the existing HTTP endpoints."""
import json
import re
import uuid
from copy import deepcopy
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from billing.checkout_options import plans_for
from billing.models import Payment
from cards.forms import CardForm
from cards.models import Card, CardChatSettings
from cards.services import save_card
from cards.template_cards import send_to_catalog
from workspaces.models import Appointment, BookingSettings, BookingSlot
from tests import test_billing as billing_fixtures, test_flexible_templates as templates
from tests.test_card_chat import configured_bot
from tests.test_images import photo


@override_settings(DEBUG=True, SECURE_SSL_REDIRECT=False, ALLOWED_HOSTS=['testserver'],
                   EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   YOOKASSA_ENABLED=True, YOOKASSA_TEST_MODE=True,
                   YOOKASSA_SHOP_ID='test-shop', YOOKASSA_SECRET_KEY='test-key')
class ReleaseFlowTests(TestCase):
    setUp = templates.FlexibleTemplateTests.setUp

    def test_registration_template_media_payment_publication_booking_and_dialog(self):
        # Publish a template using the same snapshot mechanism as the studio.
        content = deepcopy(self.card.draft)
        content.update(name='Байер', buttonLayout='tiles', buttons=[
            {'kind': 'phone', 'label': 'Позвонить', 'value': '+79001234567'}],
            textBlocks=[{'id': 'text-1234abcd', 'type': 'disclosure',
                         'title': 'Что можно заказать?', 'text': 'Одежду и аксессуары'}])
        save_card(self.admin, self.card.pk, self.card.draft_version, content)
        self.card.refresh_from_db()
        send_to_catalog(self.admin, self.card.pk, self.card.draft_version,
                        {'name': 'Байер', 'description': 'Готовая визитка', 'category': 'Услуги'})
        self.client.logout()
        response = self.client.post('/accounts/register', {
            'email': 'release-customer@example.test', 'password1': 'Release-Secret-128!',
            'password2': 'Release-Secret-128!', 'consent': 'on', 'terms': 'on'})
        self.assertEqual(response.status_code, 303, response.content)
        code = re.search(r'\b([0-9]{6})\b', mail.outbox[-1].body)[1]
        self.assertEqual(self.client.post('/accounts/registration-code', {'code': code}).status_code, 303)
        user = User.objects.get(email='release-customer@example.test')
        self.workspace = user.workspace
        self.assertFalse(user.is_staff)
        self.assertEqual(self.client.post('/app/templates', {'template_id': self.item.pk}).status_code, 303)
        card = Card.objects.get(workspace=self.workspace)
        root = f'/app/cards/{card.pk}'
        public = f'/c/{card.public_id}'
        visitor = Client(enforce_csrf_checks=True)
        self.assertEqual(visitor.get(public).status_code, 404)

        uploaded = self.client.post(root + '/icons/upload', {'file': SimpleUploadedFile('phone.svg', templates.SVG)})
        self.assertEqual(uploaded.status_code, 201, uploaded.content)
        icon = uploaded.json()['id']
        response = self.client.post(root + '/content-media', {
            'operation': 'gallery', 'draft_version': card.draft_version, 'file': photo(size=(1200, 900))})
        self.assertEqual(response.status_code, 302, response.content)
        card.refresh_from_db()
        form = CardForm.for_card(card)
        payload = {name: form[name].value() or '' for name in form.fields}
        payload.update(builder_mode='tiles', booking_enabled='True', name='Анна · байер',
                       button_items=json.dumps([{'kind': 'phone', 'label': 'Позвонить', 'value': '+79007654321',
                                                'icon': {'source': 'custom', 'customAssetId': icon}}]))
        saved = self.client.post(root + '/edit', payload, HTTP_ACCEPT='application/json')
        self.assertEqual(saved.status_code, 200, saved.content)
        card.refresh_from_db()

        token = plans_for(self.workspace, card.pk)[0]['token']
        def provider(method, path, payload=None, key=None):
            payment = Payment.objects.get(pk=payload['metadata']['order_id']) if method == 'POST' else Payment.objects.get(provider_id=path.split('/')[-1])
            data = billing_fixtures.BillingTests.data(self, payment, 'pending' if method == 'POST' else 'succeeded')
            data['confirmation'] = {'type': 'embedded', 'confirmation_token': 'ct-release-test'}
            return data
        with patch('billing.gateway.request', side_effect=provider):
            checkout = self.client.post('/app/subscription/checkout',
                {'token': token, 'offer': 'yes', 'processing': 'yes'}, HTTP_ACCEPT='application/json')
            self.assertEqual(checkout.status_code, 200, checkout.content)
            self.assertEqual(self.client.post(checkout.json()['check_url'], HTTP_ACCEPT='application/json').json()['status'], 'succeeded')
        published = self.client.post(root + '/publish', {
            'draft_version': card.draft_version, 'public_consent': 'yes'}, HTTP_ACCEPT='application/json')
        self.assertEqual(published.status_code, 200, published.content)
        page = visitor.get(public)
        self.assertContains(page, 'Что можно заказать?')
        self.assertContains(page, 'tel:+79007654321')
        self.assertEqual(visitor.get(public + f'/icon-assets/{icon}').status_code, 200)
        asset = card.draft['galleryAssetIds'][0]
        self.assertEqual(visitor.get(public + f'/assets/{asset}?size=preview').status_code, 200)
        self.assertEqual(visitor.get(public + '/qr.png').status_code, 200)
        self.assertContains(visitor.get(public + '/contact.vcf'), '+79007654321')

        # The same publication supports a private reservation and owner dialog.
        BookingSettings.objects.create(workspace=self.workspace, enabled=True, notice_minutes=0)
        start = timezone.now() + timedelta(days=1)
        slot = BookingSlot.objects.create(workspace=self.workspace, start=start, end=start + timedelta(hours=1))
        visitor.get(public + '/booking?format=json')
        def post_json(client, url, data):
            return client.post(url, json.dumps(data), content_type='application/json',
                               HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)
        booked = post_json(visitor, public + '/booking', {'slot': str(slot.pk), 'name': 'Клиент',
            'phone': '+79991234567', 'consent': True, 'requestId': str(uuid.uuid4())})
        self.assertEqual(booked.status_code, 200, booked.content)
        self.assertEqual(Appointment.objects.get().workspace_id, self.workspace.pk)
        self.assertEqual(self.client.get('/app/bookings').status_code, 200)
        self.workspace.chat_enabled = True
        self.workspace.save(update_fields=['chat_enabled'])
        CardChatSettings.objects.create(workspace=self.workspace, config=configured_bot())
        visitor.get(public + '/chat')
        waiting = post_json(visitor, public + '/chat', {'message': 'Помогите с заказом', 'requestId': str(uuid.uuid4())})
        self.assertEqual(waiting.status_code, 200, waiting.content)
        self.assertEqual(waiting.json()['status'], 'WAITING')
        reply = post_json(self.client, '/app/chats/' + waiting.json()['id'], {
            'operation': 'reply', 'message': 'Помогу!', 'requestId': str(uuid.uuid4())})
        self.assertEqual(reply.status_code, 200, reply.content)
        self.assertEqual(visitor.get(public + '/chat').json()['messages'][-1]['text'], 'Помогу!')
        self.assertEqual(Payment.objects.count(), 1)
