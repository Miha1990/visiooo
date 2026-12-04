from io import StringIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings

from accounts.models import User
from cards.management.commands.create_buyer_draft import DRAFT_ID
from cards.models import Asset, Card, CardTemplate
from workspaces.models import Workspace


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class BuyerDraftTests(TestCase):
    def setUp(self):
        self.media = TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        self.settings_override = override_settings(PRIVATE_MEDIA_ROOT=self.media.name)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.user = User.objects.create_superuser('buyer-admin@example.test', 'test-password')
        self.workspace = Workspace.objects.create(owner=self.user)

    def create(self):
        call_command('create_buyer_draft', workspace=self.workspace.pk, stdout=StringIO())

    def test_editable_private_draft_photos_contacts_and_repeat_preserves_edits(self):
        self.create()
        item = CardTemplate.objects.get(pk=DRAFT_ID)
        card = Card.objects.get(template=item)
        self.assertEqual((item.status, card.status), ('draft', 'draft'))
        self.assertFalse(item.published)
        self.assertIsNone(card.published_revision_id)
        self.assertEqual(Asset.objects.count(), 3)
        self.client.force_login(self.user)
        response = self.client.get(f'/app/cards/{card.pk}/edit?view=preview')
        self.assertContains(response, 'Ваш персональный байер')
        self.assertContains(response, 'text-ba000001')
        self.assertContains(response, 'data-layout-block="business"')
        self.assertContains(response, 'Группа Telegram')
        self.assertContains(response, 'https://max.ru/buyer_example')
        for asset in Asset.objects.all():
            photo = self.client.get(f'/app/cards/{card.pk}/assets/{asset.pk}')
            self.assertEqual(photo.status_code, 200)
            self.assertEqual(photo['Content-Type'], 'image/webp')
            self.assertTrue(b''.join(photo.streaming_content))
        card.draft['name'] = 'Изменено владельцем'
        card.save()
        self.create()
        card.refresh_from_db()
        self.assertEqual(card.draft['name'], 'Изменено владельцем')
        self.assertEqual(CardTemplate.objects.count(), 1)
        self.assertEqual(Asset.objects.count(), 3)

    def test_validation_failure_rolls_back_database_and_uploaded_files(self):
        from pathlib import Path
        with patch('cards.management.commands.create_buyer_draft.validate_content',
                   side_effect=ValidationError('Invalid content')):
            with self.assertRaises(ValidationError):
                self.create()
        self.assertFalse(CardTemplate.objects.exists())
        self.assertFalse(Asset.objects.exists())
        self.assertFalse(any(path.is_file() for path in Path(self.media.name).rglob('*')))
