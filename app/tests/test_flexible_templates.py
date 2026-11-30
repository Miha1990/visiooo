import json
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from billing.models import Subscription
from cards.designs import DEFAULT
from cards.forms import CardForm
from cards.models import Card, CardTemplate, ButtonIconAsset, LibraryIcon, Asset
from cards.services import create_card, publish_card, save_card
from cards.template_cards import start_editor, send_to_catalog
from tests.test_images import photo
from workspaces.models import Workspace, Membership

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="currentColor" d="M0 0h24v24H0z"/></svg>'


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class FlexibleTemplateTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(PRIVATE_MEDIA_ROOT=Path(folder.name))
        settings.enable()
        self.addCleanup(settings.disable)
        self.admin = User.objects.create_superuser('flex-admin@example.test', 'password')
        self.item = CardTemplate.objects.create(name='Адвокат', draft=deepcopy(DEFAULT))
        self.card = start_editor(self.admin, self.item)
        self.client.force_login(self.admin)

    def metadata(self, **kwargs):
        self.card.refresh_from_db()
        return {'name': 'Адвокат', 'description': 'Шаблон адвоката', 'category': 'Юристы',
                'draft_version': self.card.draft_version, 'shared_media': 'yes', **kwargs}

    def send(self):
        response = self.client.post(f'/control/template-cards/{self.card.pk}/publish', self.metadata())
        self.assertEqual(response.status_code, 303, response.content)
        self.item.refresh_from_db()

    def customer(self):
        user = User.objects.create_user('flex-customer@example.test', 'password')
        workspace = Workspace.objects.create(owner=user)
        Membership.objects.create(user=user, workspace=workspace)
        Subscription.objects.create(workspace=workspace, status='active', paid_until=timezone.now()+timedelta(days=10))
        self.client.force_login(user)
        return user, workspace

    def save_buttons(self, buttons, layout=None):
        self.card.refresh_from_db()
        form = CardForm.for_card(self.card)
        payload = {name: form[name].value() or '' for name in form.fields}
        payload.update(name='Образец адвоката', builder_mode='tiles', button_items=json.dumps(buttons),
                       layout_data=json.dumps(layout or {}))
        response = self.client.post(f'/app/cards/{self.card.pk}/edit', payload, headers={'Accept':'application/json'})
        self.assertEqual(response.status_code, 200, response.content)
        self.card.refresh_from_db()

    def test_same_editor_icons_layout_and_no_subscription_or_publication_controls(self):
        page = self.client.get(f'/app/cards/{self.card.pk}/edit')
        for text in ['card-builder.js', 'card-inline.js', 'icon-settings.js', 'data-template-mode="true"', 'Отправить в шаблоны']:
            self.assertContains(page, text)
        self.assertNotContains(page, 'Опубликовать визитку')
        self.assertNotContains(page, 'Для публикации нужен активный Профи')
        self.assertNotContains(page, 'id="public-url"')
        self.assertEqual(start_editor(self.admin, self.item).pk, self.card.pk)
        personal = create_card(self.admin)
        home = self.client.get('/app/cards')
        self.assertEqual(list(home.context['cards']), [personal])
        self.assertNotIn(self.card, list(self.client.get('/app/analytics').context['cards']))
        self.assertEqual(self.client.get(f'/c/{self.card.public_id}').status_code, 404)
        with self.assertRaises(ValidationError):
            publish_card(self.admin, self.card.pk, self.card.draft_version)

    def test_library_icons_blank_slots_and_geometry_survive_template_selection(self):
        LibraryIcon.objects.create(name='lucide:scale', svg=SVG.decode(), monochrome=True)
        button = {'kind':'phone', 'label':'', 'value':'', 'appearance':'plain',
                  'icon':{'source':'library','name':'lucide:scale','colorMode':'theme','size':36,'position':'only'}}
        layout = {'buttons':{'0':{'shape':'icon','iconSize':36,'height':36}}, 'buttonOrder':[0]}
        self.save_buttons([button], layout)
        self.send()
        user, workspace = self.customer()
        self.client.post('/app/templates', {'template_id':self.item.pk})
        card = Card.objects.get(workspace=workspace)
        self.assertEqual(card.draft['buttons'], [button])
        self.assertEqual(card.draft['layout'], layout)
        self.assertNotIn('phone', card.draft)
        self.assertEqual(card.draft['name'], 'Новая визитка')
        self.assertContains(self.client.get(f'/app/cards/{card.pk}/edit'), 'lucide:scale')
        with self.assertRaises(ValidationError):
            publish_card(user, card.pk, card.draft_version)
        snapshot = deepcopy(card.draft)
        self.card.draft['buttons'][0]['label'] = 'Другой'
        self.card.save()
        card.refresh_from_db()
        self.assertEqual(card.draft, snapshot)

    def test_custom_upload_is_copied_and_preview_exposes_only_published_icons(self):
        response = self.client.post(f'/app/cards/{self.card.pk}/icons/upload', {'file':SimpleUploadedFile('scale.svg',SVG)})
        self.assertEqual(response.status_code, 201)
        original = ButtonIconAsset.objects.get(pk=response.json()['id'])
        self.save_buttons([{'kind':'telegram','label':'Написать','value':'https://t.me/demo_lawyer',
                            'icon':{'source':'custom','customAssetId':str(original.pk),'colorMode':'theme'}}])
        self.send()
        # Uploading another file must not make that draft-only file visible in the catalog.
        other = self.client.post(f'/app/cards/{self.card.pk}/icons/upload', {'file':SimpleUploadedFile('other.svg', SVG)}).json()['id']
        user, workspace = self.customer()
        page = self.client.get('/app/templates')
        url = f'/app/templates/{self.item.pk}/icons/{original.pk}'
        self.assertContains(page, url)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'<svg', b''.join(response.streaming_content))
        self.assertEqual(self.client.get(f'/app/templates/{self.item.pk}/icons/{other}').status_code, 404)
        self.assertEqual(self.client.get(f'/app/icon-assets/{original.pk}').status_code, 404)
        self.client.post('/app/templates', {'template_id':self.item.pk})
        card = Card.objects.get(workspace=workspace)
        button = card.draft['buttons'][0]
        self.assertEqual(button['value'], '')
        self.assertNotEqual(button['icon']['customAssetId'], str(original.pk))
        copied = ButtonIconAsset.objects.get(pk=button['icon']['customAssetId'])
        self.assertEqual(copied.workspace, workspace)
        response = self.client.get(f'/app/icon-assets/{copied.pk}')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'<svg', b''.join(response.streaming_content))

    def test_photo_gallery_snapshot_retains_files_and_uses_shared_photos_for_customers(self):
        self.assertEqual(self.client.post('/app/assets', {'card_id':self.card.pk,'draft_version':1,'target':'avatar','image':photo()}).status_code, 303)
        self.card.refresh_from_db()
        avatar = self.card.draft['avatarAssetId']
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/content-media', {'draft_version':self.card.draft_version,'operation':'gallery','file':photo()}).status_code, 302)
        self.send()
        shared = deepcopy(self.item.published)
        self.assertIn('avatar', shared['images'])
        self.assertEqual(len(shared['carousel']['photos']), 1)
        # Removing it from the author's draft must preserve the catalog preview.
        from cards.asset_cleanup import cleanup_unused_assets
        self.card.refresh_from_db()
        self.card.draft.pop('avatarAssetId')
        self.card.save()
        cleanup_unused_assets(self.card.workspace_id)
        self.assertTrue(Asset.objects.filter(pk=avatar).exists())
        user, workspace = self.customer()
        url = f'/app/templates/{self.item.pk}/assets/{avatar}'
        self.assertContains(self.client.get('/app/templates'), url)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(b''.join(response.streaming_content))
        self.client.post('/app/templates', {'template_id':self.item.pk})
        card = Card.objects.get(workspace=workspace)
        self.assertNotIn('avatarAssetId', card.draft)
        self.assertEqual(card.draft['design']['images'], shared['images'])
        self.assertEqual(self.client.get(f"/template-photos/{shared['images']['avatar']}.webp").status_code, 200)

    def test_permissions_stale_send_and_explicit_shared_media_confirmation(self):
        self.assertEqual(self.client.post(f'/control/template-cards/{self.card.pk}/publish', self.metadata(shared_media='')).status_code, 422)
        self.assertEqual(self.client.post(f'/control/template-cards/{self.card.pk}/publish', self.metadata(draft_version=99)).status_code, 409)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'draft')
        other = User.objects.create_superuser('second-admin@example.test', 'password')
        self.client.force_login(other)
        self.assertEqual(self.client.get(f'/app/cards/{self.card.pk}/edit').status_code, 200)
        self.save_buttons([{'kind':'email','label':'Почта','value':''}])
        self.send()
        user, workspace = self.customer()
        for url in [f'/app/cards/{self.card.pk}/edit', f'/control/templates/{self.item.pk}/flexible', f'/control/template-cards/{self.card.pk}/publish']:
            self.assertIn(self.client.post(url, self.metadata()).status_code, [302,404])

    def test_legacy_design_opens_flexible_editor_only_after_explicit_post(self):
        legacy = CardTemplate.objects.create(name='Старое оформление', draft=deepcopy(DEFAULT), published=deepcopy(DEFAULT), status='published', published_version=1)
        page = self.client.get(f'/control/templates/{legacy.pk}')
        self.assertContains(page, 'Открыть редактор как у пользователя')
        self.assertFalse(Card.objects.filter(template=legacy).exists())
        response = self.client.post(f'/control/templates/{legacy.pk}/flexible')
        card = Card.objects.get(template=legacy)
        self.assertEqual(response['Location'], f'/app/cards/{card.pk}/edit')
        self.assertEqual(card.draft['design'], DEFAULT)
