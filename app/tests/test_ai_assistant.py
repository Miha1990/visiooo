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
from cards.ai_models import AccountAssistant, AIKnowledge, AIJob, assistant_defaults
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
        record = AccountAssistant.objects.create(workspace=self.workspace, config=config)
        AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title='Сколько стоит обучение?', content='Обучение стоит 1000 рублей.')
        return record

    @patch('cards.ai_assistant.get_provider')
    def test_shared_account_knowledge_history_and_isolation_from_other_accounts(self, provider):
        self.assistant()
        other = create_card(self.owner)
        publish_card(self.owner, other.pk, other.draft_version)
        from accounts.models import User
        from workspaces.models import Workspace
        foreign_owner = User.objects.create_user('foreign-ai@example.test', 'password')
        foreign_workspace = Workspace.objects.create(owner=foreign_owner)
        AIKnowledge.objects.create(workspace=foreign_workspace, kind='faq', title='Сколько стоит обучение?', content='СЕКРЕТ ДРУГОГО АККАУНТА')
        provider.return_value.generate_response.return_value = '1000 рублей'
        self.send('Сколько стоит обучение?')
        self.assertTrue(process_one())
        messages = provider.return_value.generate_response.call_args.args[0]
        self.assertIn('1000 рублей', messages[0]['content'])
        self.assertNotIn('СЕКРЕТ', json.dumps(messages, ensure_ascii=False))
        endpoint = f'/c/{other.public_id}/chat'
        self.post(endpoint, {'message': 'Сколько стоит обучение?', 'requestId': str(uuid.uuid4())}, self.visitor)
        process_one()
        messages = provider.return_value.generate_response.call_args.args[0]
        self.assertIn('1000 рублей', messages[0]['content'])
        self.assertNotIn('СЕКРЕТ', json.dumps(messages, ensure_ascii=False))
        self.assertIn('1000 рублей', [m['content'] for m in messages if m['role'] == 'assistant'])
        self.assertEqual(AccountAssistant.objects.filter(workspace=self.workspace).count(), 1)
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
    def test_auto_assistant_answers_waiting_threads_with_handoff_flag(self, provider):
        self.assistant()
        provider.return_value.generate_response.side_effect = AIUnavailable()
        self.send('Сколько стоит обучение?')
        process_one()
        thread = CardChatThread.objects.get()
        self.assertEqual(thread.status, 'WAITING')
        self.assertTrue(thread.handoff_notified)
        provider.return_value.generate_response.side_effect = None
        provider.return_value.generate_response.return_value = 'Обучение стоит 1000 рублей.'
        response = self.send('Сколько стоит обучение?').json()
        self.assertTrue(response['aiPending'])
        process_one()
        data = self.visitor.get(self.public).json()
        self.assertEqual(data['messages'][-1]['text'], 'Обучение стоит 1000 рублей.')
        self.assertEqual(AIJob.objects.order_by('-created_at').first().status, 'done')
        self.assertFalse(data['aiPending'])

    @patch('cards.ai_assistant.get_provider')
    def test_auto_assistant_waiting_reply_is_discarded_when_owner_joins(self, provider):
        self.assistant()
        self.visitor.get(self.public)
        # A previous handoff already exists in this visitor's account conversation.
        from cards.chat_views import visitor
        from django.test import RequestFactory
        request = RequestFactory().get('/')
        request.COOKIES['visiooo_chat_visitor'] = self.visitor.cookies['visiooo_chat_visitor'].value
        _, identity = visitor(request)
        thread = CardChatThread.objects.create(workspace=self.workspace, card=self.card,
            visitor_hash=identity, status='WAITING', escalated=True, handoff_notified=True)
        self.send('Сколько стоит обучение?')
        def intervene(messages):
            self.post('/app/chats/' + str(thread.pk), {'operation': 'reply', 'message': 'Отвечает владелец',
                'requestId': str(uuid.uuid4())})
            return 'Поздний автоматический ответ'
        provider.return_value.generate_response.side_effect = intervene
        process_one()
        self.assertFalse(CardChatMessage.objects.filter(text='Поздний автоматический ответ').exists())
        self.assertEqual(AIJob.objects.get().status, 'cancelled')
        # Further automatic messages do not interrupt an ACTIVE owner conversation.
        self.send('Сколько стоит обучение?')
        provider.return_value.generate_response.assert_called_once()
        self.assertEqual(AIJob.objects.count(), 1)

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

    @override_settings(AI_ENABLED=False)
    @patch('cards.ai_assistant.get_provider')
    @patch('cards.ollama.generate_reply')
    def test_keywords_and_fallback_work_independently_of_disabled_ai_server(self, legacy_provider, provider):
        self.assistant()
        from cards.models import CardChatSettings
        bot = CardChatSettings.objects.get(workspace=self.workspace).config
        greeting = self.visitor.get(self.public).json()['bot']
        self.assertEqual(greeting['welcome'], bot['welcome'])
        answer = self.send('доставка').json()
        self.assertEqual(answer['messages'][-1]['text'], 'Доставляем за 7 дней')
        self.assertFalse(answer['aiPending'])
        unknown = self.send('Неизвестный вопрос').json()
        self.assertEqual(unknown['messages'][-1]['text'], bot['fallback'])
        waiting_keyword = self.send('срочная доставка').json()
        self.assertEqual(waiting_keyword['messages'][-1]['text'], 'За 2 дня')
        self.assertEqual(waiting_keyword['status'], 'WAITING')
        self.assertFalse(AIJob.objects.exists())
        provider.assert_not_called()
        legacy_provider.assert_not_called()

    @patch('cards.ai_assistant.get_provider')
    def test_active_owner_conversation_answers_keywords_without_ai(self, provider):
        self.assistant()
        sent = self.send('доставка').json()
        CardChatThread.objects.filter(pk=sent['id']).update(escalated=True)
        owner_reply = self.post('/app/chats/' + sent['id'], {
            'operation': 'reply', 'message': 'Помогу с заказом',
            'requestId': str(uuid.uuid4()),
        })
        self.assertEqual(owner_reply.status_code, 200)
        for enabled in (True, False):
            with override_settings(AI_ENABLED=enabled):
                reply = self.send('срочная доставка').json()
                self.assertEqual(reply['status'], 'ACTIVE')
                self.assertEqual(reply['messages'][-1]['role'], 'BOT')
                self.assertEqual(reply['messages'][-1]['text'], 'За 2 дня')
        followup = self.send('Уточняю вопрос владельцу').json()
        self.assertEqual(followup['status'], 'ACTIVE')
        self.assertEqual(followup['messages'][-1]['role'], 'VISITOR')
        self.assertFalse(AIJob.objects.exists())
        provider.assert_not_called()

    @patch('cards.ai_assistant.get_provider')
    def test_keywords_work_after_ollama_failure_without_another_request(self, provider):
        self.assistant()
        provider.return_value.generate_response.side_effect = AIUnavailable()
        self.send('Сколько стоит обучение?')
        process_one()
        self.assertEqual(CardChatThread.objects.get().status, 'WAITING')
        response = self.send('доставка').json()
        self.assertEqual(response['messages'][-1]['text'], 'Доставляем за 7 дней')
        self.assertFalse(response['aiPending'])
        self.assertEqual(AIJob.objects.count(), 1)
        provider.return_value.generate_response.assert_called_once()

    @patch('cards.ai_assistant.get_provider')
    def test_keyword_cancels_pending_ai_job_and_is_not_rewritten_by_model(self, provider):
        self.assistant()
        self.send('Сколько стоит обучение?')
        response = self.send('доставка').json()
        self.assertEqual(response['messages'][-1]['text'], 'Доставляем за 7 дней')
        self.assertEqual(AIJob.objects.get().status, 'cancelled')
        self.assertFalse(process_one())
        provider.assert_not_called()

    @patch('cards.ai_assistant.get_provider')
    def test_keyword_during_generation_discards_late_model_reply(self, provider):
        self.assistant()
        self.send('Сколько стоит обучение?')
        def keyword(messages):
            response = self.send('доставка').json()
            self.assertEqual(response['messages'][-1]['text'], 'Доставляем за 7 дней')
            return 'Поздний ответ ИИ'
        provider.return_value.generate_response.side_effect = keyword
        process_one()
        self.assertEqual(AIJob.objects.get().status, 'cancelled')
        self.assertFalse(CardChatMessage.objects.filter(text='Поздний ответ ИИ').exists())

    @patch('cards.ai_assistant.get_provider')
    def test_pending_job_completes_locally_if_ai_server_disabled_after_enqueue(self, provider):
        self.assistant()
        self.send('Сколько стоит обучение?')
        from cards.models import CardChatSettings
        bot = CardChatSettings.objects.get(workspace=self.workspace).config
        with override_settings(AI_ENABLED=False):
            process_one()
        job = AIJob.objects.get()
        self.assertEqual(job.status, 'done')
        self.assertEqual(job.source, 'disabled')
        self.assertEqual(CardChatMessage.objects.order_by('-seq').first().text, bot['fallback'])
        provider.assert_not_called()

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
        url = '/app/ai'
        self.assertContains(self.client.get('/app/ai'), 'ИИ-ассистент')
        self.assertContains(self.client.get(url), 'База знаний аккаунта')
        config = {**record.config, 'enabled': 'on', 'version': record.version, 'operation': 'settings', 'mode': 'sales', 'goal': 'services'}
        self.assertEqual(self.client.post(url, config).status_code, 302)
        record.refresh_from_db()
        self.assertEqual(record.config['mode'], 'sales')
        self.assertEqual(self.client.post(url, config).status_code, 409)
        config.update(version=record.version, max_length=50)
        self.assertEqual(self.client.post(url, config).status_code, 422)
        from accounts.models import User
        from workspaces.models import Workspace
        foreign_workspace = Workspace.objects.create(owner=User.objects.create_user('foreign-knowledge@example.test', 'password'))
        foreign = AIKnowledge.objects.create(workspace=foreign_workspace, title='Чужое', content='Секрет', kind='company')
        self.assertEqual(self.client.post(url, {'operation': 'delete', 'version': record.version, 'entry_id': foreign.pk}).status_code, 404)
        self.assertTrue(AIKnowledge.objects.filter(pk=foreign.pk).exists())

    def test_save_knowledge_cancels_pending_reply_and_hands_off(self):
        record = self.assistant()
        self.send('Сколько стоит обучение?')
        response = self.client.post('/app/ai', {
            'operation': 'knowledge', 'version': record.version, 'title': 'Компания',
            'content': 'Новые сведения', 'kind': 'company', 'entry_enabled': 'on'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AIJob.objects.get().status, 'cancelled')
        self.assertEqual(CardChatThread.objects.get().status, 'WAITING')

    @patch('cards.ai_assistant.get_provider')
    def test_saved_faq_is_visible_and_answers_new_message_without_index(self, provider):
        record = self.assistant()
        AIKnowledge.objects.filter(workspace=self.workspace).delete()
        # Reproduce an unanswered question before the owner adds the missing facts.
        self.send('Как заказать доставку?')
        process_one()
        self.assertEqual(AIJob.objects.get().source, 'unknown')
        response = self.client.post('/app/ai', {
            'operation': 'knowledge', 'version': record.version, 'kind': 'faq',
            'title': 'Как заказать доставку?', 'content': 'Напишите адрес менеджеру.',
            'entry_enabled': 'on'}, follow=True)
        entry = AIKnowledge.objects.get(workspace=self.workspace)
        self.assertContains(response, 'Запись базы знаний сохранена.')
        self.assertContains(response, 'Сохранено записей: 1. Включено: 1.')
        self.assertContains(response, 'Напишите адрес менеджеру.')
        self.assertContains(response, '<details open>', html=False)
        self.assertIn(f'?entry={entry.pk}#ai-knowledge', response.redirect_chain[0][0])
        self.assertIsNone(entry.indexed_at)
        provider.return_value.generate_response.assert_not_called()
        provider.return_value.generate_response.return_value = entry.content
        self.assertTrue(self.send(entry.title).json()['aiPending'])
        process_one()
        self.assertIn(entry.content, provider.return_value.generate_response.call_args.args[0][0]['content'])
        public = self.visitor.get(self.public).json()
        self.assertEqual(public['messages'][-1]['text'], entry.content)
        self.assertFalse(public['aiPending'])

    def test_invalid_faq_does_not_report_saved_or_create_entry(self):
        record = self.assistant()
        response = self.client.post('/app/ai', {
            'operation': 'knowledge', 'version': record.version, 'kind': 'faq',
            'title': 'Новый вопрос', 'content': '', 'entry_enabled': 'on'})
        self.assertEqual(response.status_code, 422)
        self.assertFalse(AIKnowledge.objects.filter(title='Новый вопрос').exists())
        self.assertContains(response, 'Заполните тип', status_code=422)
        self.assertNotContains(response, 'Запись базы знаний сохранена.', status_code=422)

    def test_gate_requires_chat_access_and_owner(self):
        self.assertEqual(self.client.get('/app/ai').status_code, 404)
        self.assistant()
        from django.test import Client
        public = Client()
        self.assertEqual(public.get(f'/app/cards/{self.card.pk}/assistant').status_code, 302)

    def test_account_settings_work_without_cards_and_legacy_links_redirect(self):
        record = self.assistant()
        url = f'/app/cards/{self.card.pk}/assistant'
        self.assertRedirects(self.client.get(url), '/app/ai')
        self.assertEqual(self.client.post(url, {'operation': 'check'}).status_code, 307)
        self.card.delete()
        response = self.client.get('/app/ai')
        self.assertContains(response, self.owner.email)
        self.assertNotContains(response, 'Выбор визитки')
        self.assertTrue(AccountAssistant.objects.filter(pk=record.pk).exists())
        self.assertEqual(AIKnowledge.objects.filter(workspace=self.workspace).count(), 1)

    def test_enable_chat_in_user_admin_by_email_creates_account_assistant(self):
        from accounts.models import User
        from django.test import Client
        admin = User.objects.create_superuser('ai-manager@example.test', 'password')
        client = Client()
        client.force_login(admin)
        url = f'/admin/accounts/user/{self.owner.pk}/change/'
        response = client.get(url)
        prefix = response.context['inline_admin_formsets'][0].formset.prefix
        joined = timezone.localtime(self.owner.date_joined)
        response = client.post(url, {
            'email': self.owner.email, 'is_active': 'on',
            'date_joined_0': joined.strftime('%Y-%m-%d'), 'date_joined_1': joined.strftime('%H:%M:%S'),
            f'{prefix}-TOTAL_FORMS': '1', f'{prefix}-INITIAL_FORMS': '1',
            f'{prefix}-MIN_NUM_FORMS': '0', f'{prefix}-MAX_NUM_FORMS': '1',
            f'{prefix}-0-id': str(self.workspace.pk), f'{prefix}-0-owner': str(self.owner.pk),
            f'{prefix}-0-chat_enabled': 'on', '_save': 'Сохранить',
        })
        self.assertEqual(response.status_code, 302)
        self.workspace.refresh_from_db()
        self.assertTrue(self.workspace.chat_enabled)
        self.assertTrue(AccountAssistant.objects.filter(workspace=self.workspace).exists())
        self.assertContains(self.client.get('/app/ai'), self.owner.email)

    def test_same_account_can_edit_knowledge_from_another_card_but_foreign_account_cannot(self):
        record = self.assistant()
        other = create_card(self.owner)
        knowledge = AIKnowledge.objects.create(workspace=self.workspace, card=other,
            kind='company', title='Общая компания', content='Сведения')
        self.assertEqual(self.client.post('/app/ai', {'operation': 'knowledge', 'version': record.version,
            'entry_id': knowledge.pk, 'kind': 'company', 'title': 'Компания', 'content': 'Общие знания',
            'entry_enabled': 'on'}).status_code, 302)
        knowledge.refresh_from_db()
        self.assertEqual(knowledge.content, 'Общие знания')
        from accounts.models import User
        from workspaces.models import Workspace, Membership
        other_owner = User.objects.create_user('other-ai-owner@example.test', 'password')
        other_workspace = Workspace.objects.create(owner=other_owner, chat_enabled=True)
        Membership.objects.create(workspace=other_workspace, user=other_owner)
        self.client.force_login(other_owner)
        self.client.get('/app/ai')
        foreign_record = AccountAssistant.objects.get(workspace=other_workspace)
        self.assertEqual(self.client.post('/app/ai', {'operation': 'delete', 'version': foreign_record.version,
            'entry_id': knowledge.pk}).status_code, 404)
        self.assertTrue(AIKnowledge.objects.filter(pk=knowledge.pk).exists())

    @patch('cards.ai_assistant.get_provider')
    def test_account_settings_change_cancels_jobs_from_all_cards(self, provider):
        record = self.assistant()
        other = create_card(self.owner)
        publish_card(self.owner, other.pk, other.draft_version)
        self.send('Сколько стоит обучение?')
        from django.test import Client
        second_visitor = Client(enforce_csrf_checks=True)
        endpoint = f'/c/{other.public_id}/chat'
        second_visitor.get(endpoint)
        self.post(endpoint, {'message': 'Сколько стоит обучение?', 'requestId': str(uuid.uuid4())}, second_visitor)
        self.assertEqual(AIJob.objects.filter(status='pending').count(), 2)
        self.client.post('/app/ai', {**record.config, 'enabled': 'on', 'version': record.version,
            'operation': 'settings', 'mode': 'manual'})
        self.assertEqual(AIJob.objects.filter(status='cancelled').count(), 2)
        self.assertEqual(CardChatThread.objects.filter(status='WAITING').count(), 2)
        process_one()
        provider.assert_not_called()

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
        from cards.ai_context import estimate_tokens
        cost = sum(estimate_tokens(m['content']) + 6 for m in messages) + 3
        self.assertLessEqual(cost + settings.AI_MAX_OUTPUT_TOKENS + 256, settings.AI_CONTEXT_SIZE)
        self.assertIn('Приоритетная цель', messages[0]['content'])
