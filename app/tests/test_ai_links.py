from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings

from cards.ai_links import mask_links, restore_links, limit_answer, UnverifiedLink
from cards.ai_assistant import response_context, answer_question
from cards.ai_models import AIKnowledge, assistant_defaults
from tests import test_ai_assistant as assistant_tests


URL = 'https://cabinet.example.test/client-partner/invite/b882c16b-6872-4a92-aec5-7d8561a26712.1.Mixed_Signature-Case'


class LinkTests(SimpleTestCase):
    def test_signed_urls_are_replaced_with_references_and_restored_exactly(self):
        links = {}
        source = f'Перейти: [{URL}]({URL}).'
        masked = mask_links(source, links)
        self.assertNotIn(URL, masked)
        self.assertEqual(len(links), 1)
        self.assertEqual(restore_links('Ссылка: [[LINK_1]]', links), f'Ссылка: {URL}')

    def test_reproduced_typo_is_replaced_only_by_unique_known_source(self):
        links = {'[[LINK_1]]': URL}
        typo = URL.replace('b882', 'b887')
        self.assertEqual(restore_links(f'Ссылка: {typo}.', links), f'Ссылка: {URL}.')
        with self.assertRaises(UnverifiedLink):
            restore_links(typo, {**links, '[[LINK_2]]': URL.replace('b882', 'b883')})
        for answer in ['[[LINK_99]]', 'https://invented.example.test/', typo]:
            with self.subTest(answer=answer), self.assertRaises(UnverifiedLink):
                restore_links(answer, {})

    def test_url_character_limit_never_returns_a_partial_signature(self):
        self.assertEqual(limit_answer('Ссылка: ' + URL, 40), 'Ссылка:')
        self.assertEqual(limit_answer(URL, 40), '')
        self.assertEqual(limit_answer('Ссылка: ' + URL, 600), 'Ссылка: ' + URL)

    def test_parentheses_and_ipv6_addresses_are_kept_intact(self):
        for url in ['https://[::1]/path', 'https://example.test/a_(b)?token=Mixed_1#fragment']:
            links = {}
            masked = mask_links(f'({url}).', links)
            self.assertEqual(restore_links(masked, links), f'({url}).')

    def test_links_cut_out_of_context_are_not_available_to_model(self):
        from types import SimpleNamespace
        config = assistant_defaults()
        links = {}
        entry = SimpleNamespace(title='Условия', content=('Описание ' * 5000) + URL)
        messages, _ = response_context(config, 'Вопрос', [entry], link_registry=links)
        self.assertNotIn(URL, str(messages))
        self.assertEqual(links, {})
        with self.assertRaises(UnverifiedLink):
            restore_links('[[LINK_1]]', links)


@override_settings(AI_ENABLED=True, PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AssistantLinkTests(TestCase):
    setUp = assistant_tests.AssistantTests.setUp
    enable = assistant_tests.AssistantTests.enable
    assistant = assistant_tests.AssistantTests.assistant

    @patch('cards.ai_assistant.get_provider')
    def test_keyword_answer_does_not_publish_a_url_cut_by_character_limit(self, provider):
        record = self.assistant()
        record.config['max_length'] = 100
        AIKnowledge.objects.create(workspace=self.workspace, kind='keyword', title='Карго', content=URL, keywords=['карго'])
        answer, matched, source = answer_question(self.workspace, record.config, 'Карго', card=self.card)
        self.assertEqual(source, 'link_limit')
        self.assertFalse(matched)
        self.assertEqual(answer, record.config['no_answer'])
        provider.return_value.generate_response.assert_not_called()

    @patch('cards.ai_assistant.get_provider')
    def test_cargo_reply_restores_approved_url_and_rejects_urls_from_old_history(self, provider):
        record = self.assistant()
        AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title='Карго', content='Ссылка: ' + URL)
        for reply in ['Ссылка: [[LINK_1]]', 'Ссылка: ' + URL.replace('b882', 'b887')]:
            provider.return_value.generate_response.return_value = reply
            answer, matched, source = answer_question(self.workspace, record.config, 'Карго', card=self.card)
            self.assertEqual(answer, 'Ссылка: ' + URL)
            self.assertTrue(matched)
            self.assertEqual(source, 'ollama')
            system = provider.return_value.generate_response.call_args.args[0][0]['content']
            self.assertNotIn(URL, system)
            self.assertIn('[[LINK_1]]', system)
        provider.return_value.generate_response.return_value = 'https://old.example.test/invite/old-token'
        answer, matched, source = answer_question(self.workspace, record.config, 'Карго',
            history=[{'role': 'BOT', 'text': 'https://old.example.test/invite/old-token'}], card=self.card)
        self.assertFalse(matched)
        self.assertEqual(source, 'link_unverified')
        self.assertEqual(answer, record.config['no_answer'])
