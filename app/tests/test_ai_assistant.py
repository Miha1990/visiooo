from datetime import timedelta
import json
import uuid
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ValidationError
from django.test import TestCase, SimpleTestCase, override_settings
from django.utils import timezone

from tests import test_card_chat as chat_tests
from cards.ai_assistant import answer_question, build_messages, index_entry, validate_config
from cards.ai_models import CardAssistant, AIKnowledge, AIJob, assistant_defaults
from cards.ai_provider import AIUnavailable, AIBusy
from cards.ai_worker import process_one
from cards.models import CardChatMessage, CardChatThread
from cards.services import create_card, publish_card


@override_settings(AI_ENABLED=True, PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AssistantTests(TestCase):
    setUp = chat_tests.CardChatTests.setUp
    enable = chat_tests.CardChatTests.enable
    post = chat_tests.CardChatTests.post
    send = chat_tests.CardChatTests.send

    def assistant(self, mode='auto'):
        self.enable()
        config = assistant_defaults()
        config.update(enabled=True, mode=mode)
        record = CardAssistant.objects.create(card=self.card, config=config)
        AIKnowledge.objects.create(card=self.card, kind='faq', title='Сколько стоит обучение?', content='Обучение стоит 1000 рублей.')
        return record

    @patch('cards.ai_assistant.get_provider')
    def test_isolated_knowledge_and_same_account_card_history(self, provider):
        self.assistant()
        other = create_card(self.owner)
        publish_card(self.owner, other.pk, other.draft_version)
        AIKnowledge.objects.create(card=other, kind='faq', title='Сколько стоит обучение?', content='СЕКРЕТ ДРУГОЙ ВИЗИТКИ')
        provider.return_value.generate_response.return_value = '1000 рублей'
        self.send('Сколько стоит обучение?')
        self.assertTrue(process_one())
        messages = provider.return_value.generate_response.call_args.args[0]
        self.assertIn('1000 рублей', messages[0]['content'])
        self.assertNotIn('СЕКРЕТ', json.dumps(messages, ensure_ascii=False))
        record = CardAssistant.objects.create(card=other, config={**assistant_defaults(), 'enabled': True, 'mode': 'auto'})
        endpoint = f'/c/{other.public_id}/chat'
        self.post(endpoint, {'message': 'Сколько стоит обучение?', 'requestId': str(uuid.uuid4())}, self.visitor)
        process_one()
        messages = provider.return_value.generate_response.call_args.args[0]
        self.assertIn('СЕКРЕТ', messages[0]['content'])
        self.assertNotIn('1000 рублей', json.dumps(messages, ensure_ascii=False))
        self.assertEqual(CardChatThread.objects.count(), 1)

    @patch('cards.ai_assistant.get_provider')
    def test_manual_proposes_without_public_reply_then_owner_edits(self, provider):
        self.assistant('manual')
        provider.return_value.generate_response.return_value = 'Предлагаемый ответ'
        sent = self.send('Сколько стоит обучение?').json()
        self.assertEqual(sent['status'], 'WAITING')
        process_one()
        public = self.visitor.get(self.public).json()
        self.assertEqual(len(public['messages']), 1)
        self.assertNotIn('aiSuggestion', public)
        url = '/app/chats/' + sent['id']
        owner = self.client.get(url).json()
        self.assertEqual(owner['aiSuggestion'], 'Предлагаемый ответ')
        response = self.post(url, {'operation': 'reply', 'message': 'Мой исправленный ответ', 'requestId': str(uuid.uuid4())})
        self.assertEqual(response.json()['messages'][-1]['role'], 'OWNER')
        self.assertEqual(AIJob.objects.get().status, 'cancelled')

    @patch('cards.ai_assistant.get_provider')
    def test_semi_unknown_hands_off_without_inventing(self, provider):
        record = self.assistant('semi')
        self.send('Какая погода на Марсе?')
        process_one()
        provider.return_value.generate_response.assert_not_called()
        data = self.visitor.get(self.public).json()
        self.assertEqual(data['status'], 'WAITING')
        self.assertEqual(data['messages'][-1]['text'], record.config['no_answer'])

    @patch('cards.ai_assistant.get_provider')
    def test_owner_reply_during_generation_cancels_stale_answer(self, provider):
        self.assistant('manual')
        sent = self.send('Сколько стоит обучение?').json()
        def intervene(messages):
            self.post('/app/chats/' + sent['id'], {'operation': 'reply', 'message': 'Уже ответил', 'requestId': str(uuid.uuid4())})
            return 'Поздний ответ ИИ'
        provider.return_value.generate_response.side_effect = intervene
        process_one()
        self.assertEqual(AIJob.objects.get().status, 'cancelled')
        self.assertFalse(CardChatMessage.objects.filter(text='Поздний ответ ИИ').exists())

    @patch('cards.ai_assistant.get_provider')
    def test_new_question_supersedes_pending_job_and_retry_deduplicates(self, provider):
        self.assistant()
        provider.return_value.generate_response.return_value = 'Ответ'
        key = str(uuid.uuid4())
        self.send('Первый вопрос', key=key)
        self.send('Первый вопрос', key=key)
        self.assertEqual(AIJob.objects.count(), 1)
        self.send('Сколько стоит обучение?')
        self.assertEqual(AIJob.objects.filter(status='cancelled').count(), 1)
        process_one()
        provider.return_value.generate_response.assert_called_once()
        self.assertEqual(CardChatMessage.objects.filter(role='BOT').count(), 1)

    @patch('cards.ai_assistant.get_provider')
    def test_busy_requeues_and_lease_recovers_with_fencing(self, provider):
        self.assistant()
        self.send('Сколько стоит обучение?')
        provider.return_value.generate_response.side_effect = AIBusy()
        self.assertFalse(process_one())
        job = AIJob.objects.get()
        self.assertEqual(job.status, 'pending')
        self.assertEqual(job.attempts, 0)
        AIJob.objects.filter(pk=job.pk).update(status='running', lease_until=timezone.now()-timedelta(seconds=1))
        provider.return_value.generate_response.side_effect = None
        provider.return_value.generate_response.return_value = 'Ответ после перезапуска'
        self.assertTrue(process_one())
        self.assertEqual(CardChatMessage.objects.filter(role='BOT').count(), 1)

    @patch('cards.ai_assistant.get_provider')
    def test_disabled_publication_and_disabled_chat_cancel_jobs(self, provider):
        self.assistant()
        self.send('Сколько стоит обучение?')
        self.card.status = 'draft'
        self.card.save(update_fields=['status'])
        process_one()
        provider.assert_not_called()
        self.assertEqual(AIJob.objects.get().status, 'cancelled')

    @patch('cards.ai_assistant.get_provider')
    def test_embedding_index_stale_versions_and_model_change(self, provider):
        self.assistant()
        entry = AIKnowledge.objects.get()
        provider.return_value.generate_embedding.return_value = [.1, .2, .3]
        self.assertEqual(index_entry(entry), 1)
        entry.refresh_from_db()
        self.assertEqual(entry.embedding_model, settings.AI_EMBEDDING_MODEL)
        AIKnowledge.objects.filter(pk=entry.pk).update(version=entry.version + 1, content='Новое содержание')
        self.assertEqual(index_entry(entry), 0)

    def test_owner_forms_validation_versions_and_foreign_knowledge(self):
        record = self.assistant()
        url = f'/app/cards/{self.card.pk}/assistant'
        self.assertContains(self.client.get('/app/ai'), 'ИИ-ассистент')
        self.assertContains(self.client.get(url), 'База знаний этой визитки')
        config = {**record.config, 'enabled': 'on', 'version': record.version, 'operation': 'settings', 'mode': 'sales', 'goal': 'services'}
        self.assertEqual(self.client.post(url, config).status_code, 302)
        record.refresh_from_db()
        self.assertEqual(record.config['mode'], 'sales')
        self.assertEqual(self.client.post(url, config).status_code, 409)
        config.update(version=record.version, max_length=50)
        self.assertEqual(self.client.post(url, config).status_code, 422)
        other = create_card(self.owner)
        foreign = AIKnowledge.objects.create(card=other, title='Чужое', content='Секрет', kind='company')
        self.assertEqual(self.client.post(url, {'operation': 'delete', 'version': record.version, 'entry_id': foreign.pk}).status_code, 404)
        self.assertTrue(AIKnowledge.objects.filter(pk=foreign.pk).exists())

    def test_save_knowledge_cancels_pending_reply_and_hands_off(self):
        record = self.assistant()
        self.send('Сколько стоит обучение?')
        response = self.client.post(f'/app/cards/{self.card.pk}/assistant', {
            'operation': 'knowledge', 'version': record.version, 'title': 'Компания',
            'content': 'Новые сведения', 'kind': 'company', 'entry_enabled': 'on'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AIJob.objects.get().status, 'cancelled')
        self.assertEqual(CardChatThread.objects.get().status, 'WAITING')

    def test_gate_requires_chat_access_and_owner(self):
        self.assertEqual(self.client.get('/app/ai').status_code, 404)
        self.assistant()
        from django.test import Client
        public = Client()
        self.assertEqual(public.get(f'/app/cards/{self.card.pk}/assistant').status_code, 302)

    @patch('cards.ai_assistant.get_provider')
    def test_index_commands_respect_disabled_card_and_index_active_knowledge(self, provider):
        from django.core.management import call_command
        from io import StringIO
        record = self.assistant('off')
        call_command('index_ai_knowledge', stdout=StringIO())
        provider.assert_not_called()
        record.config['mode'] = 'auto'
        record.save()
        provider.return_value.generate_embedding.return_value = [.1, .2, .3]
        call_command('process_ai', stdout=StringIO())
        self.assertIsNotNone(AIKnowledge.objects.get().indexed_at)


class PromptTests(SimpleTestCase):
    def test_config_validation_and_conservative_context_budget(self):
        config = assistant_defaults()
        for update in [{'mode': 'invented'}, {'enabled': 'true'}, {'max_length': 5}, {'goal': 'custom'}]:
            with self.assertRaises(ValidationError):
                validate_config({**config, **update})
        config.update(business='Описание ' * 500, mode='sales')
        from types import SimpleNamespace
        entries = [SimpleNamespace(title='Услуга', content='Подробности ' * 1000)]
        messages = build_messages(config, 'Вопрос ' * 200, entries,
                                  [{'role': 'VISITOR', 'text': 'Старый вопрос' * 1000}])
        cost = sum(len(m['content'].encode()) + 32 for m in messages)
        self.assertLessEqual(cost + settings.AI_MAX_OUTPUT_TOKENS + 128, settings.AI_CONTEXT_SIZE)
        self.assertIn('Приоритетная цель', messages[0]['content'])
