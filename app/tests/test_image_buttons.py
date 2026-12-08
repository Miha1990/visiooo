import json
from copy import deepcopy
from django.core.exceptions import ValidationError
from django.test import TestCase
from cards.element_blocks import upload_element
from cards.forms import CardForm
from cards.services import save_card, publish_card
from cards.validation import validate_content
from tests import test_images as fixtures


class ImageButtonTests(TestCase):
    setUp = fixtures.ImageTests.setUp

    def prepare(self):
        content = deepcopy(self.card.draft)
        content['textBlocks'] = [
            {'id': 'text-1234abcd', 'type': 'elements', 'title': 'Кнопка', 'text': '', 'items': []},
            {'id': 'text-87654321', 'title': 'Товары', 'type': 'disclosure', 'text': 'Содержимое каталога'},
        ]
        save_card(self.user, self.card.pk, self.card.draft_version, content)
        self.card.refresh_from_db()
        upload_element(self.user, self.card.pk, self.card.draft_version, 'text-1234abcd', fixtures.photo())
        self.card.refresh_from_db()
        return deepcopy(self.card.draft)

    def test_actions_and_independent_image_sizes_survive_form_and_publication(self):
        content = self.prepare()
        item = content['textBlocks'][0]['items'][0]
        item['label'] = 'Открыть каталог'
        content['layout'] = {'elements': {item['id']: {'widthPercent': 55, 'widthMode': 'percent', 'height': 90, 'radius': 12, 'photoStyle': 'circle-shadow'}}}
        for action, expected in [
            ({'kind': 'block', 'target': 'text-87654321'}, 'data-image-block-target="text-87654321"'),
            ({'kind': 'link', 'target': 'https://example.com/catalog'}, 'href="https://example.com/catalog"'),
            ({'kind': 'phone', 'target': '+79991234567'}, 'href="tel:+79991234567"'),
        ]:
            with self.subTest(action=action):
                item['action'] = action
                form = CardForm.for_card(self.card)
                payload = {name: form[name].value() or '' for name in form.fields}
                payload.update(text_blocks_data=json.dumps(content['textBlocks']), layout_data=json.dumps(content['layout']))
                form = CardForm.for_card(self.card, payload)
                self.assertTrue(form.is_valid(), form.errors)
                save_card(self.user, self.card.pk, self.card.draft_version, form.content)
                self.card.refresh_from_db()
                publish_card(self.user, self.card.pk, self.card.draft_version)
                self.card.refresh_from_db()
                self.assertEqual(self.card.published_revision.content['layout']['elements'], content['layout']['elements'])
                page = self.client.get(f'/c/{self.card.public_id}')
                self.assertContains(page, expected)
                self.assertContains(page, f'data-layout-element="{item["id"]}"')
                self.assertContains(page, 'card-image-actions.js')
                self.assertContains(page, 'Содержимое каталога')
                self.assertContains(page, 'data-photo-link')

    def test_invalid_or_unsafe_actions_are_rejected(self):
        content = self.prepare()
        for action in [
            {'kind': 'link', 'target': 'javascript:alert(1)'},
            {'kind': 'link', 'target': 'data:text/html,test'},
            {'kind': 'link', 'target': 'https://user:password@example.com'},
            {'kind': 'block', 'target': 'text-1234abcd'},
            {'kind': 'block', 'target': 'text-deadbeef'},
            {'kind': 'block', 'target': 'unknown'},
            {'kind': 'phone', 'target': '79991234567'},
            {'kind': 'phone', 'target': '+79991234567;ext=12'},
            {'kind': 'script', 'target': 'alert(1)'},
            {'kind': 'link', 'target': ''},
        ]:
            value = deepcopy(content)
            value['textBlocks'][0]['items'][0]['action'] = action
            with self.subTest(action=action), self.assertRaises(ValidationError):
                validate_content(value, workspace=self.workspace)
        value = deepcopy(content)
        value['textBlocks'][0]['items'][0].update(kind='pdf', action={'kind': 'link', 'target': 'https://example.com'})
        with self.assertRaises(ValidationError):
            validate_content(value, workspace=self.workspace)
        value = deepcopy(content)
        first = value['textBlocks'][0]['items'][0]
        first['action'] = {'kind': 'block', 'target': 'text-87654321'}
        second = {**first, 'id': 'item-87654321', 'action': {'kind': 'block', 'target': 'text-1234abcd'}}
        value['textBlocks'][1].update(type='elements', items=[second])
        with self.assertRaises(ValidationError):
            validate_content(value, workspace=self.workspace)

    def test_gallery_photo_can_be_an_image_button(self):
        content = self.prepare()
        asset = content['textBlocks'][0]['items'][0]['assetId']
        content['galleryAssetIds'] = [asset]
        item = content['textBlocks'][0]['items'][0]
        del item['assetId']
        item.update(kind='photo', photoId=asset, action={'kind': 'block', 'target': 'text-87654321'})
        validate_content(content, workspace=self.workspace)
        save_card(self.user, self.card.pk, self.card.draft_version, content)
        self.card.refresh_from_db()
        publish_card(self.user, self.card.pk, self.card.draft_version)
        page = self.client.get(f'/c/{self.card.public_id}')
        self.assertContains(page, 'data-image-block-target="text-87654321"')
        self.assertNotContains(page, f'data-slide-id="{asset}"')
