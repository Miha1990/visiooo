import json
from unittest.mock import patch

from django.test import TestCase, override_settings

from tests import test_ai_assistant as assistant_tests
from cards.ai_assistant import answer_question, build_messages
from cards.ai_goals import initial_goals, route_goals, goal_context
from cards.ai_models import CardAIGoals, AIJob, AIKnowledge, AccountAssistant
from cards.ai_worker import process_one
from cards.models import CardChatThread
from cards.services import create_card, publish_card


@override_settings(AI_ENABLED=True, PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class GoalTests(TestCase):
    setUp = assistant_tests.AssistantTests.setUp
    enable = assistant_tests.AssistantTests.enable
    post = assistant_tests.AssistantTests.post
    send = assistant_tests.AssistantTests.send
    assistant = assistant_tests.AssistantTests.assistant

    def policy(self):
        policy = initial_goals({'goal': 'training'})
        for goal in policy['goals']:
            goal.update(description='', activation='', keywords='', instruction='', action='', url='', handoff='')
            goal['enabled'] = goal['id'] in ('training', 'products')
        product = next(g for g in policy['goals'] if g['id'] == 'products')
        product.update(description='Покупка товаров', activation='Хочет купить товар', keywords='товар, купить',
                       instruction='Помоги выбрать товар.', action='Открыть каталог', url='https://example.test/shop',
                       handoff='Нужна индивидуальная скидка')
        policy.update(strategy='Уточни потребность.', forbidden='Не обещай скидку.')
        return policy

    def payload(self, record, policy, card=None):
        data = dict(operation='goals', version=record.version, goal_card=str((card or self.card).pk),
                    primary=policy['primary'], strategy=policy['strategy'], forbidden=policy['forbidden'],
                    **{'goals-TOTAL_FORMS': len(policy['goals']), 'goals-INITIAL_FORMS': len(policy['goals'])})
        for i, goal in enumerate(policy['goals']):
            for key, value in goal.items():
                if key == 'enabled':
                    if value:
                        data[f'goals-{i}-{key}'] = 'on'
                else:
                    data[f'goals-{i}-{key}'] = value
        return data

    def test_save_multiple_custom_goals_and_per_card_isolation(self):
        record = self.assistant()
        policy = self.policy()
        policy['goals'].append(dict(id='custom_exhibition', name='Посещение выставки', priority=80, enabled=True,
                                    description='Пригласить на выставку'))
        other = create_card(self.owner)
        response = self.client.post('/app/ai', self.payload(record, policy), follow=True)
        self.assertContains(response, 'Цели визитки сохранены.')
        self.assertContains(response, 'Посещение выставки')
        saved = CardAIGoals.objects.get(card=self.card).config
        self.assertEqual(saved['primary'], 'training')
        self.assertEqual(sum(g['enabled'] for g in saved['goals']), 3)
        self.assertEqual(saved['forbidden'], policy['forbidden'])
        self.assertFalse(CardAIGoals.objects.filter(card=other).exists())
        other_page = self.client.get(f'/app/ai?card={other.pk}')
        self.assertNotContains(other_page, 'Посещение выставки')
        record.refresh_from_db()
        original = record.config.copy()
        data = {**original, 'enabled': 'on', 'version': record.version, 'operation': 'settings'}
        data.pop('goal')
        data.pop('custom_goal')
        self.assertEqual(self.client.post('/app/ai', data).status_code, 302)
        record.refresh_from_db()
        self.assertEqual(record.config['goal'], original['goal'])
        self.assertEqual(CardAIGoals.objects.get(card=self.card).config, saved)

    def test_invalid_primary_url_and_stale_version_never_write(self):
        record = self.assistant()
        policy = self.policy()
        policy['primary'] = 'support'  # Disabled.
        response = self.client.post('/app/ai', self.payload(record, policy))
        self.assertContains(response, 'Выберите одну включённую', status_code=422)
        self.assertFalse(CardAIGoals.objects.exists())
        policy['primary'] = 'products'
        policy['goals'][1]['url'] = 'javascript:alert(1)'
        self.assertEqual(self.client.post('/app/ai', self.payload(record, policy)).status_code, 422)
        policy['goals'][1]['url'] = ''
        data = self.payload(record, policy)
        data['version'] = record.version + 1
        self.assertEqual(self.client.post('/app/ai', data).status_code, 409)
        self.assertFalse(CardAIGoals.objects.exists())

    def test_foreign_card_and_malformed_card_rejected(self):
        from accounts.models import User
        self.assistant()
        from workspaces.models import Workspace
        from cards.models import Card
        foreign = Card.objects.create(workspace=Workspace.objects.create(owner=User.objects.create_user('goals-foreign@example.test', 'password')))
        self.assertEqual(self.client.get(f'/app/ai?card={foreign.pk}').status_code, 404)
        self.assertEqual(self.client.get('/app/ai?card=broken').status_code, 404)
        record = AccountAssistant.objects.get(workspace=self.workspace)
        self.assertEqual(self.client.post('/app/ai', self.payload(record, self.policy(), foreign)).status_code, 404)
        self.assertFalse(CardAIGoals.objects.exists())

    @patch('cards.ai_assistant.get_provider')
    def test_semantic_intent_overrides_primary_and_uses_history_and_all_goal_fields(self, provider):
        record = self.assistant()
        policy = self.policy()
        CardAIGoals.objects.create(card=self.card, config=policy)
        provider.return_value.generate_response.side_effect = [
            '{"goal_id":"products","handoff":false}', 'Выберите товар в каталоге.']
        history = [{'role': 'VISITOR', 'text': 'Раньше интересовался обучением.'}]
        question = 'Хочу приобрести товар, без обучения.'
        AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title=question, content='Товар можно выбрать в каталоге.')
        answer, matched, _ = answer_question(self.workspace, record.config, question, history, card=self.card)
        self.assertTrue(matched)
        self.assertIn('каталоге', answer)
        calls = provider.return_value.generate_response.call_args_list
        self.assertIn(history[0]['text'], calls[0].args[0][1]['content'])
        prompt = calls[1].args[0][0]['content']
        self.assertIn('[[LINK_1]]', prompt)
        self.assertNotIn('https://example.test/shop', prompt)
        self.assertIn('Помоги выбрать товар.', prompt)
        self.assertIn('Не обещай скидку.', prompt)
        self.assertIn('Уточни потребность.', prompt)
        self.assertIn('Хочет купить товар', prompt)
        self.assertNotIn('Продажа обучения', prompt)

    @patch('cards.ai_assistant.get_provider')
    def test_goal_handoff_transitions_existing_chat_to_waiting(self, provider):
        record = self.assistant()
        CardAIGoals.objects.create(card=self.card, config=self.policy())
        provider.return_value.generate_response.side_effect = [
            '{"goal_id":"products","handoff":true}', 'Скидку уточнит владелец.']
        self.send('Сколько стоит обучение?')
        process_one()
        self.assertEqual(CardChatThread.objects.get().status, 'WAITING')
        self.assertEqual(AIJob.objects.get().status, 'done')
        self.assertEqual(self.visitor.get(self.public).json()['messages'][-1]['text'], 'Скидку уточнит владелец.')

    @patch('cards.ai_assistant.get_provider')
    def test_disabled_foreign_and_unknown_goals_cannot_be_selected(self, provider):
        policy = self.policy()
        for reply in ['{"goal_id":"support","handoff":true}', '{"goal_id":"foreign"}', 'invalid', '[]']:
            provider.return_value.generate_response.return_value = reply
            self.assertEqual(route_goals(provider.return_value, policy, 'Вопрос', []), ([], False))

    def test_legacy_custom_goal_is_available_without_rewriting_old_data(self):
        record = self.assistant()
        record.config.update(goal='custom', custom_goal='Помочь с выставкой')
        record.save()
        self.assertContains(self.client.get('/app/ai'), 'Помочь с выставкой')
        self.assertFalse(CardAIGoals.objects.exists())

    def test_saving_goals_cancels_running_generation(self):
        record = self.assistant()
        self.send('Сколько стоит обучение?')
        self.assertEqual(self.client.post('/app/ai', self.payload(record, self.policy())).status_code, 302)
        self.assertEqual(AIJob.objects.get().status, 'cancelled')

    @patch('cards.ai_assistant.get_provider')
    def test_same_account_other_card_never_receives_custom_goal_details(self, provider):
        record = self.assistant()
        policy = self.policy()
        policy['goals'][1]['instruction'] = 'СЕКРЕТ ЦЕЛИ ПЕРВОЙ ВИЗИТКИ'
        CardAIGoals.objects.create(card=self.card, config=policy)
        other = create_card(self.owner)
        publish_card(self.owner, other.pk, other.draft_version)
        CardAIGoals.objects.create(card=other, config=self.policy())
        provider.return_value.generate_response.side_effect = ['{"goal_id":"products"}', 'Ответ']
        answer_question(self.workspace, record.config, 'Сколько стоит обучение?', card=other)
        self.assertNotIn('СЕКРЕТ', json.dumps(provider.return_value.generate_response.call_args_list, default=str, ensure_ascii=False))

    def test_saving_valid_settings_is_independent_of_context_size(self):
        record = self.assistant()
        policy = self.policy()
        policy['forbidden'] = 'Запрет ' * 140
        response = self.client.post('/app/ai', self.payload(record, policy))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(CardAIGoals.objects.get(card=self.card).config['forbidden'], policy['forbidden'].strip())

    @override_settings(AI_CONTEXT_SIZE=4096, AI_MAX_OUTPUT_TOKENS=150)
    def test_all_valid_goal_fields_save_even_if_future_context_needs_reduction(self):
        record = self.assistant()
        policy = self.policy()
        for i in range(9):
            policy['goals'].append(dict(id=f'custom_extra_{i}', name=f'Цель {i}', enabled=True, priority=50))
        for goal in policy['goals']:
            goal.update(enabled=True, description='Описание ' * 44, activation='Условие ' * 49,
                        keywords='слово ' * 33, instruction='Инструкция ' * 54, action='Действие ' * 22,
                        handoff='Передать ' * 44, url='https://example.test/catalog')
        policy.update(strategy='Стратегия ' * 100, forbidden='Запрет ' * 140)
        response = self.client.post('/app/ai', self.payload(record, policy), follow=True)
        self.assertContains(response, 'Цели визитки сохранены.')
        self.assertContains(response, 'Расчёт токенов контекста')
        self.assertContains(response, 'Резерв ответа: 150')
        self.assertEqual(len(CardAIGoals.objects.get(card=self.card).config['goals']), 16)

    @patch('cards.ai_assistant.get_provider')
    def test_runtime_diagnostics_show_counts_only_for_selected_card(self, provider):
        from cards.ai_context import load_report
        record = self.assistant()
        CardAIGoals.objects.create(card=self.card, config=self.policy())
        provider.return_value.generate_response.side_effect = ['{"goal_id":"products"}', 'Ответ']
        answer_question(self.workspace, record.config, 'Сколько стоит обучение?', card=self.card)
        report = load_report(self.workspace, self.card)
        self.assertIn('routing', report)
        self.assertIn('response', report)
        self.assertNotIn('Сколько стоит обучение?', str(report))
        page = self.client.get(f'/app/ai?card={self.card.pk}')
        self.assertContains(page, 'Последняя сборка контекста этой визитки')
        self.assertContains(page, 'Релевантные знания (до 3 записей)')
        other = create_card(self.owner)
        self.assertIsNone(self.client.get(f'/app/ai?card={other.pk}').context['last_context_report'])

    @patch('cards.ai_assistant.get_provider')
    def test_runtime_overflow_hands_off_and_records_exact_components(self, provider):
        from cards.ai_context import load_report
        record = self.assistant()
        policy = self.policy()
        policy['forbidden'] = '禁' * 1000
        CardAIGoals.objects.create(card=self.card, config=policy)
        provider.return_value.generate_response.return_value = '{"goal_id":"products"}'
        with override_settings(AI_CONTEXT_SIZE=1024, AI_MAX_OUTPUT_TOKENS=150):
            answer, matched, source = answer_question(self.workspace, record.config, 'Сколько стоит обучение?', card=self.card)
        self.assertFalse(matched)
        self.assertEqual(source, 'context_limit')
        self.assertEqual(answer, record.config['no_answer'])
        # A routing request is allowed; an overflowing answer prompt is never sent.
        self.assertEqual(provider.return_value.generate_response.call_count, 1)
        report = load_report(self.workspace, self.card)['response']
        self.assertTrue(report['overflow'])
        self.assertIn('Запреты', report['exceeded_components'])

    def test_goal_prompt_stays_inside_context_budget(self):
        from django.conf import settings
        record = self.assistant()
        policy = self.policy()
        context = goal_context(policy, [policy['goals'][1]], False)
        messages = build_messages(record.config, 'Вопрос ' * 300, [], [], context)
        from cards.ai_context import estimate_tokens
        cost = sum(estimate_tokens(m['content']) + 6 for m in messages) + 3
        self.assertLessEqual(cost, settings.AI_CONTEXT_SIZE - settings.AI_MAX_OUTPUT_TOKENS - 256)

    @patch('cards.ai_assistant.get_provider')
    def test_smaller_context_after_save_shrinks_dynamic_content(self, provider):
        record = self.assistant()
        CardAIGoals.objects.create(card=self.card, config=self.policy())
        provider.return_value.generate_response.side_effect = ['{"goal_id":"products"}', 'Ответ']
        with override_settings(AI_CONTEXT_SIZE=2048):
            answer, matched, source = answer_question(self.workspace, record.config, 'Сколько стоит обучение?', card=self.card)
        self.assertTrue(matched)
        self.assertEqual(source, 'ollama')
        self.assertEqual(answer, 'Ответ')
        self.assertIn('Не обещай скидку.', provider.return_value.generate_response.call_args.args[0][0]['content'])

    @patch('cards.ai_assistant.get_provider')
    def test_owner_reply_during_intent_selection_prevents_late_ai_publication(self, provider):
        self.assistant('manual')
        CardAIGoals.objects.create(card=self.card, config=self.policy())
        sent = self.send('Сколько стоит обучение?').json()
        def intervene(messages):
            response = self.post('/app/chats/' + sent['id'], {'operation': 'reply', 'message': 'Владелец уже ответил',
                                                            'requestId': 'ed968a32-c4f3-4459-a23c-20a45237bdf9'})
            self.assertEqual(response.status_code, 200)
            return '{"goal_id":"products"}'
        replies = iter([intervene, lambda messages: 'Поздний ответ ИИ'])
        provider.return_value.generate_response.side_effect = lambda messages: next(replies)(messages)
        process_one()
        self.assertEqual(AIJob.objects.get().status, 'cancelled')
        data = self.visitor.get(self.public).json()
        self.assertEqual(data['messages'][-1]['text'], 'Владелец уже ответил')
