from types import SimpleNamespace
from unittest.mock import patch

from django.core.cache import caches
from django.test import SimpleTestCase, override_settings

from cards.ai_context import estimate_tokens, clip_tokens, pack_context, ContextOverflow
from cards.ai_assistant import response_context
from cards.ai_goals import goal_parts, routing_context, initial_goals
from cards.ai_models import assistant_defaults


@override_settings(AI_CONTEXT_SIZE=4096, AI_MAX_OUTPUT_TOKENS=150, AI_CHAT_MODEL='qwen3:4b-instruct')
class ContextTests(SimpleTestCase):
    def policy(self):
        policy = initial_goals({'goal': 'training'})
        policy.update(forbidden='Не выдумывай скидки.', strategy='Уточни потребность.')
        for g in policy['goals']:
            g.update(instruction='Помоги с обучением.' if g['enabled'] else 'СЕКРЕТ ВЫКЛЮЧЕННОЙ ЦЕЛИ',
                     description='Описание', activation='Если клиент спрашивает', keywords='курс')
        return policy

    def assert_budget(self, messages, report):
        # Count complete assembled messages, independently of component accounting.
        actual = sum(estimate_tokens(m['content']) + 6 for m in messages) + 3
        self.assertLessEqual(actual + 150 + 256, 4096)
        self.assertLessEqual(report['total_tokens'], 4096)
        self.assertEqual(report['output_tokens'], 150)
        self.assertEqual(sum(m['role'] == 'system' for m in messages), 1)

    def test_estimate_is_not_character_or_utf8_byte_count(self):
        for text in ['Обучение доставке из Китая ' * 100, 'Customer support questions ' * 100]:
            self.assertLess(estimate_tokens(text), len(text))
            self.assertLess(estimate_tokens(text), len(text.encode('utf8')))
        self.assertGreater(estimate_tokens(' ' * 1000), 0)
        self.assertLessEqual(estimate_tokens(clip_tokens('Обучение ' * 100, 50)), 50)

    def test_answer_uses_one_goal_and_never_uses_disabled_or_unselected_instructions(self):
        policy = self.policy()
        second = policy['goals'][1]
        second.update(enabled=True, instruction='ИНСТРУКЦИЯ ДРУГОЙ ЦЕЛИ')
        parts = goal_parts(policy, [policy['goals'][0], second, policy['goals'][2]], False)
        messages, report = response_context(assistant_defaults(), 'Хочу обучаться', [], goal_parts=parts)
        text = messages[0]['content']
        self.assertIn('Помоги с обучением.', text)
        self.assertNotIn('ИНСТРУКЦИЯ ДРУГОЙ ЦЕЛИ', text)
        self.assertNotIn('СЕКРЕТ ВЫКЛЮЧЕННОЙ ЦЕЛИ', text)
        self.assertEqual(text.count('Не выдумывай скидки.'), 1)
        self.assert_budget(messages, report)

    def test_long_knowledge_business_question_and_history_shrink_without_changing_prohibitions(self):
        config = assistant_defaults()
        config['business'] = 'Описание деятельности ' * 500
        policy = self.policy()
        policy['forbidden'] = 'Не обещай скидки. ' * 50
        entries = [SimpleNamespace(title=f'Релевантное знание {i}', content='Условия обучения ' * 1000) for i in range(3)]
        entries.append(SimpleNamespace(title='ЧЕТВЁРТАЯ ЗАПИСЬ', content='НЕ ДОЛЖНА ПОПАСТЬ'))
        history = [{'role': 'VISITOR', 'text': f'Старый вопрос {i} ' * 300} for i in range(6)]
        messages, report = response_context(config, 'Последний вопрос ' * 1000, entries, history,
                                             goal_parts=goal_parts(policy, [policy['goals'][0]], False))
        self.assertIn(policy['forbidden'], messages[0]['content'])
        self.assertNotIn('ЧЕТВЁРТАЯ ЗАПИСЬ', messages[0]['content'])
        self.assertTrue(report['trimmed'])
        rows = {c['key']: c for c in report['components']}
        self.assertTrue(rows['question']['trimmed'])
        self.assertTrue(rows['history']['trimmed'])
        self.assertTrue(rows['knowledge']['trimmed'])
        self.assertFalse(rows['forbidden']['trimmed'])
        self.assert_budget(messages, report)

    def test_history_keeps_recent_turns_and_never_duplicates_latest_question(self):
        messages, report = pack_context([dict(key='system', label='Правила', text='Правила', required=True)],
                                        'Текущий вопрос', [
                                            {'role': 'VISITOR', 'text': 'УСТАРЕВШЕЕ ' * 4000},
                                            {'role': 'OWNER', 'text': 'Последний ответ'},
                                            {'role': 'VISITOR', 'text': 'Текущий вопрос'}])
        self.assertIn('Последний ответ', str(messages))
        self.assertEqual(str(messages).count('Текущий вопрос'), 1)
        self.assert_budget(messages, report)

    def test_route_has_no_goal_instructions_and_shrinks_large_catalog_and_history(self):
        policy = self.policy()
        for i in range(9):
            policy['goals'].append(dict(id=f'custom_{i}', enabled=True, name=f'Цель {i}', priority=50,
                                        description='Описание ' * 45, activation='Условия ' * 45,
                                        keywords='Ключевые слова ' * 15, handoff='Передать ' * 45,
                                        instruction='НЕ ПЕРЕДАВАТЬ ИНСТРУКЦИЮ В КАТАЛОГ'))
        messages, report = routing_context(policy, 'Хочу товар', [{'role': 'VISITOR', 'text': 'История ' * 1000}])
        self.assertNotIn('НЕ ПЕРЕДАВАТЬ ИНСТРУКЦИЮ', str(messages))
        self.assertNotIn('СЕКРЕТ ВЫКЛЮЧЕННОЙ ЦЕЛИ', str(messages))
        for i in range(9):
            self.assertIn(f'custom_{i}', messages[0]['content'])
        self.assertTrue(next(c for c in report['components'] if c['key'] == 'catalog')['trimmed'])
        self.assert_budget(messages, report)

    def test_required_overflow_reports_component_and_never_truncates_rules(self):
        with self.assertRaises(ContextOverflow) as caught:
            pack_context([dict(key='forbidden', label='Запреты', text='禁' * 5000, required=True)], 'Вопрос')
        report = caught.exception.report
        self.assertTrue(report['overflow'])
        self.assertEqual(report['exceeded_components'], ['Запреты'])
        self.assertGreater(report['total_tokens'], 4096)

    def test_truncation_never_sends_part_of_signed_url(self):
        url = 'https://example.test/invite/MixedCase_SignedToken-' * 5
        clipped = clip_tokens('Ссылка ' + url, 30)
        self.assertNotIn('https://', clipped)

    def test_count_report_is_disposable_and_contains_no_prompt_text(self):
        from cards.ai_context import save_report, load_report
        workspace, card = SimpleNamespace(pk=11), SimpleNamespace(pk=22)
        _, report = response_context(assistant_defaults(), 'СЕКРЕТ КЛИЕНТА', [])
        save_report(workspace, card, {'response': report})
        saved = load_report(workspace, card)
        self.assertNotIn('СЕКРЕТ КЛИЕНТА', str(saved))
        self.assertIsNone(load_report(SimpleNamespace(pk=12), card))
        with patch.object(caches['content'], 'set', side_effect=ConnectionError):
            save_report(workspace, card, {'response': report})
