import json
from copy import deepcopy
from io import BytesIO
from PIL import Image
from django.core.exceptions import ValidationError
from django.test import TestCase, Client
from django.urls import reverse
from cards.images import upload_avatar, remove_avatar
from cards.models import Asset
from cards.services import publish_card, save_card, Conflict
from cards.validation import validate_content
from tests import test_images as fixtures


class AvatarCropTests(TestCase):
    setUp = fixtures.ImageTests.setUp

    def test_preview_normalizes_supported_formats_without_saving_anything(self):
        version = self.card.draft_version
        for format in ('JPEG', 'PNG', 'HEIF', 'AVIF'):
            response = self.client.post(reverse('avatar_crop_preview', args=[self.card.pk]), {'image': fixtures.photo(format)})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response['Content-Type'], 'image/webp')
            self.assertIn('no-store', response['Cache-Control'])
            with Image.open(BytesIO(response.content)) as image:
                self.assertEqual(image.format, 'WEBP')
                self.assertEqual(image.size, (80, 60))
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft_version, version)
        self.assertFalse(Asset.objects.exists())

    def test_preview_is_private_and_requires_csrf_and_a_valid_photo(self):
        url = reverse('avatar_crop_preview', args=[self.card.pk])
        self.assertEqual(Client().post(url, {'image': fixtures.photo()}).status_code, 302)
        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.user)
        self.assertEqual(protected.post(url, {'image': fixtures.photo()}).status_code, 403)
        self.assertEqual(self.client.post(url, {}).status_code, 422)
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.assertEqual(self.client.post(url, {'image': SimpleUploadedFile('broken.jpg', b'broken')}).status_code, 422)
        from accounts.models import User
        stranger = User.objects.create_user('crop-stranger@example.test', 'password')
        self.client.force_login(stranger)
        self.assertEqual(self.client.post(url, {'image': fixtures.photo()}).status_code, 404)
        self.assertFalse(Asset.objects.exists())

    def test_upload_saves_frame_with_original_and_publication_controls_visibility(self):
        crop = {'x': 17.5, 'y': 80, 'zoom': 2.25}
        response = self.client.post(reverse('upload_asset'), {'card_id': self.card.pk, 'draft_version': self.card.draft_version,
            'target': 'avatar', 'image': fixtures.photo(size=(1200, 800)), 'avatar_crop': json.dumps(crop)})
        self.assertEqual(response.status_code, 303)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['layout']['avatarCrop'], crop)
        asset = Asset.objects.get(pk=self.card.draft['avatarAssetId'])
        self.assertEqual((asset.width, asset.height), (1200, 800))
        publish_card(self.user, self.card.pk, self.card.draft_version)
        public = reverse('public', args=[self.card.public_id])
        self.assertContains(self.client.get(public), '--avatar-crop-x:17.5%')
        content = deepcopy(self.card.draft)
        content['layout']['avatarCrop'] = {'x': 50, 'y': 50, 'zoom': 1}
        save_card(self.user, self.card.pk, self.card.draft_version, content)
        self.card.refresh_from_db()
        self.assertContains(self.client.get(public), '--avatar-crop-x:17.5%')
        publish_card(self.user, self.card.pk, self.card.draft_version)
        self.assertContains(self.client.get(public), '--avatar-crop-zoom:1')
        self.assertEqual(Asset.objects.count(), 1)

    def test_replacement_and_removal_reset_avatar_frame_only(self):
        upload_avatar(self.user, self.card.pk, self.card.draft_version, fixtures.photo(), crop={'x': 0, 'y': 100, 'zoom': 3})
        self.card.refresh_from_db()
        upload_avatar(self.user, self.card.pk, self.card.draft_version, fixtures.photo(), target='header')
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['layout']['avatarCrop']['zoom'], 3)
        upload_avatar(self.user, self.card.pk, self.card.draft_version, fixtures.photo())
        self.card.refresh_from_db()
        self.assertNotIn('avatarCrop', self.card.draft['layout'])
        upload_avatar(self.user, self.card.pk, self.card.draft_version, fixtures.photo(), crop={'x': 10, 'y': 30, 'zoom': 2})
        self.card.refresh_from_db()
        remove_avatar(self.user, self.card.pk, self.card.draft_version)
        self.card.refresh_from_db()
        self.assertNotIn('avatarCrop', self.card.draft['layout'])
        self.assertIn('headerAssetId', self.card.draft)

    def test_invalid_frame_and_stale_upload_cannot_modify_the_draft(self):
        for crop in ({'x': -1, 'y': 50, 'zoom': 1}, {'x': 50, 'y': 101, 'zoom': 1},
                     {'x': 50, 'y': 50, 'zoom': 6}, {'x': True, 'y': 50, 'zoom': 1},
                     {'x': 50, 'y': 50, 'zoom': float('nan')}, {'x': 50, 'y': 50}):
            with self.subTest(crop=crop), self.assertRaises(ValidationError):
                upload_avatar(self.user, self.card.pk, self.card.draft_version, fixtures.photo(), crop=crop)
        with self.assertRaises(ValidationError):
            upload_avatar(self.user, self.card.pk, self.card.draft_version, fixtures.photo(), target='header', crop={'x': 50, 'y': 50, 'zoom': 1})
        with self.assertRaises(Conflict):
            upload_avatar(self.user, self.card.pk, self.card.draft_version + 1, fixtures.photo(), crop={'x': 50, 'y': 50, 'zoom': 1})
        self.assertFalse(Asset.objects.exists())
        content = deepcopy(self.card.draft)
        content['layout'] = {'avatarCrop': {'x': 50, 'y': 50, 'zoom': float('nan')}}
        with self.assertRaises(ValidationError):
            validate_content(content)
