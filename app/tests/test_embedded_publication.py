from django.core import signing
from django.test import TestCase, override_settings

from accounts.models import LegalAcceptance
from billing import services
from billing.checkout_options import plans_for
from billing.models import Payment
from cards.services import create_card
from tests import test_billing as fixtures


@override_settings(DEBUG=True, ALLOWED_HOSTS=['testserver'], SECURE_SSL_REDIRECT=False,
    YOOKASSA_ENABLED=True, YOOKASSA_SHOP_ID='test-shop', YOOKASSA_SECRET_KEY='test-key',
    YOOKASSA_TEST_MODE=True, PUBLIC_BASE_URL='http://testserver')
class EmbeddedPublicationTests(TestCase):
    setUp = fixtures.BillingTests.setUp
    data = fixtures.BillingTests.data

    def card_and_token(self):
        card = create_card(self.user)
        return card, plans_for(self.workspace, card.pk)[0]['token']

    def checkout(self, token, **extra):
        return self.client.post('/app/subscription/checkout',
            {'token': token, 'offer': 'yes', 'processing': 'yes', **extra}, HTTP_ACCEPT='application/json')

    def provider(self, method, path, payload=None, key=None):
        payment = Payment.objects.get(pk=payload['metadata']['order_id']) if method == 'POST' else Payment.objects.get(provider_id=path.split('/')[-1])
        if method == 'POST':
            self.assertEqual(payload['confirmation'], {'type': 'embedded'})
            self.assertEqual(payload['amount']['value'], '199.00')
            self.assertNotIn('save_payment_method', payload)
        data = self.data(payment, 'pending')
        data['confirmation'] = {'type': 'embedded', 'confirmation_token': 'ct-embedded-test'}
        return data

    def test_plans_are_in_publication_window_and_payment_is_idempotent_without_redirect(self):
        card, token = self.card_and_token()
        page = self.client.get(f'/app/cards/{card.pk}/edit')
        self.assertContains(page, 'data-publication-plans')
        self.assertContains(page, 'Оплатить и опубликовать')
        self.assertNotContains(page, 'Оплатить подписку можно в разделе')
        self.api.side_effect = self.provider
        for _ in range(2):
            response = self.checkout(token, amount='0.01', period='year')
            self.assertEqual(response.status_code, 200, response.content)
            self.assertNotIn('Location', response)
            self.assertEqual(response.json()['confirmation_token'], 'ct-embedded-test')
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(LegalAcceptance.objects.count(), 2)
        self.sub.refresh_from_db();self.assertFalse(self.sub.is_active)
        card.refresh_from_db();self.assertEqual(card.status, 'draft')

    def test_verified_payment_enables_publication_in_place_and_browser_cannot_fake_success(self):
        card, token = self.card_and_token();self.api.side_effect = self.provider
        response = self.checkout(token);payment = Payment.objects.get()
        check_url = response.json()['check_url']
        pending = self.client.post(check_url, {'status': 'succeeded'}, HTTP_ACCEPT='application/json')
        self.assertEqual(pending.json()['status'], 'pending')
        self.sub.refresh_from_db();self.assertFalse(self.sub.is_active)
        self.api.side_effect = lambda *args, **kwargs: self.data(Payment.objects.get(pk=payment.pk), 'succeeded')
        paid = self.client.post(check_url, HTTP_ACCEPT='application/json')
        self.assertEqual(paid.json()['status'], 'succeeded')
        self.sub.refresh_from_db();self.assertTrue(self.sub.is_active)
        published = self.client.post(f'/app/cards/{card.pk}/publish',
            {'draft_version': card.draft_version, 'public_consent': 'yes'}, HTTP_ACCEPT='application/json')
        self.assertEqual(published.status_code, 200, published.content)
        self.assertTrue(published.json()['published']);self.assertNotIn('Location', published)

    def test_consent_card_binding_and_provider_errors_never_grant_access(self):
        card, token = self.card_and_token()
        self.assertEqual(self.checkout(token, processing='').status_code, 422)
        signed = signing.loads(token, salt='checkout');signed['card_id'] = '00000000-0000-0000-0000-000000000001'
        self.assertEqual(self.checkout(signing.dumps(signed, salt='checkout')).status_code, 404)
        self.assertFalse(Payment.objects.exists())
        from billing.gateway import GatewayError
        self.api.side_effect = GatewayError('Сервис временно недоступен')
        failed = self.checkout(token)
        self.assertEqual(failed.status_code, 502);self.assertNotIn('Location', failed)
        self.sub.refresh_from_db();self.assertFalse(self.sub.is_active)

    def test_lost_checkout_response_can_resume_the_same_payment(self):
        from billing.gateway import GatewayError
        card, token = self.card_and_token()
        keys = []

        def provider(method, path, payload=None, key=None):
            if method == 'POST':
                keys.append(key)
                if len(keys) == 1:
                    # The provider may have accepted the order before a timeout.
                    raise GatewayError('Ответ платёжного сервиса не получен')
            return self.provider(method, path, payload, key)

        self.api.side_effect = provider
        failed = self.checkout(token)
        self.assertEqual(failed.status_code, 502)
        resumed = self.checkout(token)
        self.assertEqual(resumed.status_code, 200, resumed.content)
        self.assertEqual(resumed.json()['status'], 'pending')
        self.assertEqual(len(keys), 2)
        self.assertEqual(keys[0], keys[1])
        self.assertEqual(Payment.objects.count(), 1)
        self.assertEqual(LegalAcceptance.objects.count(), 2)
        self.sub.refresh_from_db(); self.assertFalse(self.sub.is_active)
        card.refresh_from_db(); self.assertEqual(card.status, 'draft')
