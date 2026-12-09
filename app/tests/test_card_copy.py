from copy import deepcopy

from django.test import TestCase, Client, override_settings

from accounts.models import User
from cards.asset_cleanup import cleanup_unused_assets
from cards.images import upload_avatar
from cards.models import Asset, Card, CardTemplate
from cards.services import create_card, delete_card, publish_card, save_card
from tests.test_images import photo
from tests import test_visual_editor as fixtures
from workspaces.models import Workspace, Membership


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class CardCopyTests(TestCase):
    setUp = fixtures.VisualEditorTests.setUp

    def copy(self, source=None):
        return self.client.post('/app/cards', {
            'create_mode': 'copy', 'source_card': (source or self.card).pk})

    def test_plus_offers_creation_modes_and_source_selection(self):
        response = self.client.get('/app/cards')
        for text in ('Создать с нуля', 'Создать по шаблону', 'Создать копированием', 'Создать копию'):
            self.assertContains(response, text)
        self.assertNotContains(response, 'id="copy-source-card"')
        self.assertContains(response, f'name="source_card" value="{self.card.pk}"')
        second = create_card(self.user)
        second.draft.update(name='Second card', title='Designer')
        second.save()
        response = self.client.get('/app/cards', {'card': second.pk})
        self.assertContains(response, 'id="copy-source-card"')
        self.assertContains(response, f'<option value="{second.pk}" selected>Second card — Designer</option>')
        self.assertContains(response, f'<option value="{self.card.pk}"')
        response = self.copy(second)
        copy = Card.objects.exclude(pk__in=[self.card.pk, second.pk]).get()
        self.assertEqual(response['Location'], f'/app/cards/{copy.pk}/edit')
        self.assertEqual(copy.draft, second.draft)

    def test_copy_retains_latest_data_styles_and_images_with_own_url(self):
        asset = upload_avatar(self.user, self.card.pk, self.card.draft_version, photo())
        self.card.refresh_from_db()
        content = deepcopy(self.card.draft)
        content.update(name='My name', title='Designer', company='My company', bio='My biography',
            buttonLayout='tiles', buttons=[{'kind':'phone','label':'Call me','value':'+79991234567',
                'style':{'variant':'glass','backgroundOpacity':35,'radius':24}}],
            textBlocks=[{'id':'text-1234abcd','type':'disclosure','title':'Services','text':'My services'}],
            blockSettings={'text-1234abcd':{'style':{'fontSize':24,'textColor':'#123456'}}},
            layout={'order':['avatar','identity','contacts','text-1234abcd']})
        save_card(self.user, self.card.pk, self.card.draft_version, content)
        self.card.refresh_from_db()
        publish_card(self.user, self.card.pk, self.card.draft_version)
        self.card.refresh_from_db()
        content['bio'] = 'Latest draft text'
        save_card(self.user, self.card.pk, self.card.draft_version, content)
        response = self.copy()
        copy = Card.objects.exclude(pk=self.card.pk).get()
        self.assertEqual(response['Location'], f'/app/cards/{copy.pk}/edit')
        self.assertEqual(copy.draft, content)
        self.assertNotEqual(copy.public_id, self.card.public_id)
        self.assertTrue(copy.reserved_addresses.filter(address=copy.public_id).exists())
        self.assertEqual(copy.status, 'draft')
        self.assertIsNone(copy.published_revision_id)
        self.assertEqual(copy.revisions.count(), 0)
        changed = deepcopy(copy.draft)
        changed['buttons'][0]['label'] = 'Another label'
        save_card(self.user, copy.pk, copy.draft_version, changed)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft, content)
        self.assertNotEqual(self.card.published_revision.content['bio'], content['bio'])
        with self.captureOnCommitCallbacks(execute=True):
            delete_card(self.user, self.card.pk)
        cleanup_unused_assets(self.space.pk)
        self.assertTrue(Asset.objects.filter(pk=asset.pk).exists())
        self.assertContains(self.client.get(f'/app/cards/{copy.pk}/edit'), str(asset.pk))

    def test_copy_respects_paid_and_free_card_limits(self):
        self.assertEqual(self.copy().status_code, 303)
        self.assertEqual(self.copy().status_code, 303)
        self.assertEqual(self.space.card_set.count(), 3)
        self.copy()
        self.assertEqual(self.space.card_set.count(), 3)
        self.sub.status = 'expired'
        self.sub.paid_until = None
        self.sub.save()
        self.copy()
        self.assertEqual(self.space.card_set.count(), 3)

    def test_copy_rejects_foreign_deleted_and_template_sources(self):
        other = User.objects.create_user('copy-other@example.test', 'password')
        workspace = Workspace.objects.create(owner=other)
        Membership.objects.create(workspace=workspace, user=other)
        foreign = create_card(other)
        self.assertEqual(self.copy(foreign).status_code, 404)
        template = CardTemplate.objects.create(name='Admin template')
        source = Card.objects.create(workspace=self.space, template=template)
        self.assertEqual(self.copy(source).status_code, 404)
        source.template = None
        source.status = 'deleted'
        source.save()
        self.assertEqual(self.copy(source).status_code, 404)
        self.assertEqual(self.space.card_set.exclude(status='deleted').filter(template__isnull=True).count(), 1)

    def test_missing_source_and_csrf_cannot_create_copy(self):
        for source in ('', 'invalid-id'):
            response = self.client.post('/app/cards', {'create_mode':'copy','source_card':source})
            self.assertEqual(response.status_code, 303)
        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.user)
        self.assertEqual(protected.post('/app/cards', {'create_mode':'copy','source_card':self.card.pk}).status_code, 403)
        self.assertEqual(self.space.card_set.count(), 1)

    def test_create_from_scratch_does_not_inherit_selected_card(self):
        self.card.draft.update(name='Existing name', title='Existing title')
        self.card.save()
        self.client.post('/app/cards', {'create_mode':'blank','source_card':self.card.pk})
        copy = Card.objects.exclude(pk=self.card.pk).get()
        self.assertEqual(copy.draft['name'], 'Новая визитка')
        self.assertNotIn('title', copy.draft)
