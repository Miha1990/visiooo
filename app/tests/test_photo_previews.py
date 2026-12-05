from io import BytesIO
from unittest.mock import patch
from PIL import Image
from django.test import TestCase, Client, override_settings
from django.urls import reverse
from cards.asset_cleanup import cleanup_unused_assets
from cards.images import private_storage, normalize_image
from cards.models import TemplatePhoto
from cards.photo_previews import preview_key
from cards.services import publish_card, save_card
from tests import test_images as fixtures

photo=fixtures.photo


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class PhotoPreviewTests(TestCase):
    setUp=fixtures.ImageTests.setUp
    upload=fixtures.ImageTests.upload

    def read(self,response):
        return b''.join(response.streaming_content)

    def test_preview_is_small_cached_and_original_remains_full_resolution(self):
        asset=self.upload(photo(size=(2400,1600)))
        url=reverse('preview_asset',args=[self.card.pk,asset.pk])
        full=self.read(self.client.get(url));small=self.read(self.client.get(url+'?size=preview'))
        self.assertLess(len(small),len(full))
        with Image.open(BytesIO(small)) as image:self.assertEqual(image.size,(640,427));self.assertFalse(image.getexif())
        with Image.open(BytesIO(full)) as image:self.assertEqual(image.size,(2400,1600))
        with patch('cards.photo_previews.Image.open',side_effect=AssertionError('Cached previews must not decode again')):
            self.assertEqual(self.read(self.client.get(url+'?size=preview')),small)
        self.assertTrue(private_storage().exists(preview_key(asset.object_key)))
        self.assertEqual(self.read(self.client.get(url)),full)

    def test_preview_obeys_draft_and_publication_permissions(self):
        asset=self.upload(photo(size=(1200,800)));url=reverse('public_asset',args=[self.card.public_id,asset.pk])+'?size=preview'
        visitor=Client();self.assertEqual(visitor.get(url).status_code,404)
        self.assertEqual(visitor.get(reverse('preview_asset',args=[self.card.pk,asset.pk])+'?size=preview').status_code,302)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        response=visitor.get(url);self.assertEqual(response.status_code,200);self.assertIn('no-store',response['Cache-Control']);self.read(response)
        other=self.upload(photo(size=(1000,700)))
        self.assertEqual(visitor.get(reverse('public_asset',args=[self.card.public_id,other.pk])+'?size=preview').status_code,404)
        response=visitor.get(url);self.assertEqual(response.status_code,200);self.read(response)

    def test_preview_failure_falls_back_to_original_and_small_images_are_not_upscaled(self):
        asset=self.upload(photo(size=(1200,800)));url=reverse('preview_asset',args=[self.card.pk,asset.pk])
        full=self.read(self.client.get(url))
        with patch('cards.photo_previews.cached_preview',side_effect=OSError('disk full')):
            self.assertEqual(self.read(self.client.get(url+'?size=preview')),full)
        small=self.upload(photo(size=(80,60)));url=reverse('preview_asset',args=[self.card.pk,small.pk])
        self.assertEqual(self.read(self.client.get(url+'?size=preview')),self.read(self.client.get(url)))
        self.assertFalse(private_storage().exists(preview_key(small.object_key)))

    def test_cleanup_removes_both_original_and_preview(self):
        asset=self.upload(photo(size=(1200,800)))
        self.read(self.client.get(reverse('preview_asset',args=[self.card.pk,asset.pk])+'?size=preview'))
        draft=dict(self.card.draft);draft.pop('avatarAssetId');save_card(self.user,self.card.pk,self.card.draft_version,draft)
        cleanup_unused_assets(self.workspace.pk)
        self.assertFalse(private_storage().exists(asset.object_key));self.assertFalse(private_storage().exists(preview_key(asset.object_key)))

    def test_template_photo_previews_and_cleanup_keep_full_source(self):
        data,_,_=normalize_image(photo(size=(1800,1200)))
        item=TemplatePhoto.objects.create(name='Образец',image=data);url=reverse('template_photo',args=[item.pk])
        small=self.read(self.client.get(url+'?size=preview'))
        with Image.open(BytesIO(small)) as image:self.assertEqual(image.width,640)
        from django.test.utils import CaptureQueriesContext
        from django.db import connection
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.read(self.client.get(url+'?size=preview')),small)
        self.assertEqual(len(queries),1);self.assertNotIn('"image"',queries[0]['sql'])
        self.assertEqual(self.read(self.client.get(url)),data)
        key=preview_key(f'template-previews/{item.pk}');self.assertTrue(private_storage().exists(key))
        with self.captureOnCommitCallbacks(execute=True):item.delete()
        self.assertFalse(private_storage().exists(key))
