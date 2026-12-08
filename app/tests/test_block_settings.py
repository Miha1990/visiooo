import json
from copy import deepcopy
from django.core.exceptions import ValidationError
from django.test import TestCase
from cards.forms import CardForm
from cards.services import save_card, publish_card
from cards.validation import validate_content
from tests import test_visual_editor as fixtures


class BlockSettingsTests(TestCase):
    setUp = fixtures.VisualEditorTests.setUp

    def test_settings_save_publish_and_survive_older_forms(self):
        settings = {'carousel': {'collapsible': True, 'opacity': 65, 'style': {'variant': 'glass', 'glassBlur': 12, 'radius': 18, 'borderWidth': 2}},
                    'text-a1234567': {'collapsible': False, 'opacity': 0}}
        form = CardForm.for_card(self.card, {
            'draft_version': self.card.draft_version, 'name': 'Магазин',
            'template': 'classic', 'accent': '#2457db',
            'block_settings': json.dumps(settings)})
        self.assertTrue(form.is_valid(), form.errors)
        save_card(self.user, self.card.pk, self.card.draft_version, form.content)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['blockSettings'], settings)
        self.assertEqual(json.loads(CardForm.for_card(self.card).initial['block_settings']), settings)
        publish_card(self.user, self.card.pk, self.card.draft_version)
        self.card.refresh_from_db()
        response = self.client.get(f'/c/{self.card.public_id}')
        self.assertContains(response, 'data-card-block-settings')
        self.assertContains(response, 'card-block-settings.js')
        self.assertEqual(self.card.published_revision.content['blockSettings'], settings)
        legacy = CardForm.for_card(self.card, {
            'draft_version': self.card.draft_version, 'name': 'Магазин',
            'template': 'classic', 'accent': '#2457db'})
        self.assertTrue(legacy.is_valid(), legacy.errors)
        self.assertEqual(legacy.content['blockSettings'], settings)

    def test_settings_reject_unknown_keys_and_invalid_values(self):
        for settings in ({'unknown': {}}, {'bio': {'opacity': -1}},
                         {'bio': {'opacity': 101}}, {'bio': {'opacity': '50'}},
                         {'bio': {'collapsible': 'yes'}}, {'bio': {'html': '<script>'}},
                         {'bio': {'style': {'variant': 'script'}}}, {'bio': {'style': {'padding': -1}}},
                         {'bio': {'style': {'backgroundColor': 'url(https://example.test)'}}}):
            content = deepcopy(self.card.draft)
            content['blockSettings'] = settings
            with self.subTest(settings=settings), self.assertRaises(ValidationError):
                validate_content(content)
