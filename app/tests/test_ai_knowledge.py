import json
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings, Client
from django.utils import timezone

from tests import test_ai_assistant as assistant_tests
from cards.ai_assistant import answer_question, retrieve, index_entry
from cards.ai_knowledge import KnowledgeForm
from cards.ai_knowledge_access import client_entries
from cards.ai_models import AIKnowledge, AIKnowledgeTraining, AIJob, AIRequestLease
from cards.ai_provider import AIUnavailable, AIBusy, request_slot
from cards.ai_training import process_training_one, split_text
from cards.ai_worker import process_one
from cards.services import create_card, publish_card


@override_settings(AI_ENABLED=True, PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class KnowledgeTests(TestCase):
    setUp = assistant_tests.AssistantTests.setUp
    enable = assistant_tests.AssistantTests.enable
    post = assistant_tests.AssistantTests.post
    send = assistant_tests.AssistantTests.send
    assistant = assistant_tests.AssistantTests.assistant

    def upload(self, rows):
        return SimpleUploadedFile('knowledge.json', json.dumps(rows, ensure_ascii=False).encode(), content_type='application/json')

    def import_rows(self, record, rows, follow=False):
        return self.client.post('/app/ai', {'operation': 'import_json', 'version': record.version,
                                         'json_file': self.upload(rows)}, follow=follow)

    def bulk(self, record, page, action, selected=()):
        return self.client.post('/app/ai', {'operation': 'bulk', 'version': record.version,
            'snapshot': page.context['knowledge_snapshot'], 'all_snapshot': page.context['knowledge_all_snapshot'],
            'bulk_action': action, 'selected': list(map(str, selected))})

    def review(self, record, entry, operation='approve', **kwargs):
        return self.client.post('/app/ai', {'operation': operation, 'version': record.version, 'entry_id': entry.pk,
                                          'entry_version': entry.version, 'reviewed': 'on', **kwargs})

    def model_result(self, quote, **kwargs):
        return json.dumps({'records': [{'kind': 'faq', 'category': 'Цены', 'title': 'Какова цена?',
            'question': 'Какова цена?', 'content': quote, 'alternatives': ['Сколько стоит?'],
            'keywords': [], 'evidence': quote, 'prices': [], 'conditions': [], 'conflicts': [], 'missing': [], **kwargs}],
            'warnings': []}, ensure_ascii=False)

    def test_import_only_creates_preview_and_ignores_trusted_server_fields(self):
        record = self.assistant()
        original = AIKnowledge.objects.get()
        rows = [{'kind': 'product', 'title': 'Книга', 'content': 'Цена 500 рублей.', 'category': 'Товары',
                 'status': 'approved', 'embedding': [1, 2], 'usage_count': 99, 'workspace': 'foreign',
                 'alternatives': ['Есть книги?'], 'keywords': ['КНИГА'], 'valid_on': '2026-12-12'}]
        self.assertEqual(self.import_rows(record, rows).status_code, 302)
        draft = AIKnowledge.objects.exclude(pk=original.pk).get()
        self.assertEqual(draft.status, 'pending')
        self.assertEqual(draft.embedding, [])
        self.assertFalse(draft.enabled)
        self.assertEqual(draft.usage_count, 0)
        self.assertEqual(draft.workspace_id, self.workspace.pk)
        self.assertEqual(str(draft.valid_on), '2026-12-12')
        self.assertNotIn(draft.pk, [e.pk for e in client_entries(self.workspace, draft.title, self.card)])
        self.assertEqual(index_entry(draft), 0)
        original.refresh_from_db()
        self.assertEqual(original.content, 'Обучение стоит 1000 рублей.')
        record.refresh_from_db()
        self.assertEqual(record.version, 1)

    def test_bad_json_is_atomic_and_schema_types_are_checked(self):
        record = self.assistant()
        good = {'kind': 'faq', 'title': 'Вопрос', 'content': 'Ответ'}
        for bad in [dict(good, content={}), dict(good, alternatives='text'), dict(good, priority=True),
                    dict(good, assigned_cards='uuid'), dict(good, enabled='false')]:
            self.assertEqual(self.import_rows(record, [good, bad]).status_code, 422)
            self.assertEqual(AIKnowledge.objects.count(), 1)
            self.assertFalse(AIKnowledgeTraining.objects.exists())
        response = self.client.post('/app/ai', {'operation': 'import_json', 'version': record.version,
            'json_file': SimpleUploadedFile('bad.json', b'[{"title":"a","title":"b"}]')})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.import_rows(record, {'schema_version': 2, 'entries': [good]}).status_code, 422)

    def test_duplicate_and_conflict_preview_never_overwrites_approved_answer(self):
        record = self.assistant()
        original = AIKnowledge.objects.get()
        response = self.import_rows(record, [{'title': original.title, 'content': 'Обучение стоит 2000 рублей.'}], follow=True)
        draft = AIKnowledge.objects.get(status='pending')
        self.assertEqual(draft.duplicate_of_id, original.pk)
        self.assertTrue(draft.analysis['conflicts'])
        self.assertContains(response, 'Возможный дубль')
        self.assertEqual(AIKnowledge.objects.get(pk=original.pk).content, original.content)
        page = self.client.get('/app/ai')
        self.assertEqual(self.bulk(record, page, 'approve_all').status_code, 302)
        draft.refresh_from_db()
        self.assertEqual(draft.status, 'pending')
        self.assertEqual(self.review(record, draft).status_code, 302)
        draft.refresh_from_db()
        self.assertEqual(draft.status, 'approved')

    def test_bulk_confirmation_uses_snapshot_and_never_approves_unseen_proposals(self):
        record = self.assistant()
        draft = AIKnowledge.objects.create(workspace=self.workspace, title='Адрес', content='Наш офис в Казани.', kind='company', status='pending')
        page = self.client.get('/app/ai')
        unseen = AIKnowledge.objects.create(workspace=self.workspace, title='Новое', content='Ещё не просмотрено', kind='faq', status='pending')
        self.assertEqual(self.bulk(record, page, 'approve_all').status_code, 302)
        draft.refresh_from_db()
        unseen.refresh_from_db()
        self.assertEqual(draft.status, 'approved')
        self.assertEqual(unseen.status, 'pending')
        record.refresh_from_db()
        self.assertEqual(record.version, 2)
        stale = self.bulk(record, page, 'delete', [draft.pk])
        self.assertEqual(stale.status_code, 409)
        self.assertTrue(AIKnowledge.objects.filter(pk=draft.pk).exists())

    def test_import_and_pending_edit_do_not_cancel_live_chat_jobs(self):
        record = self.assistant()
        self.send('Сколько стоит обучение?')
        self.assertEqual(self.import_rows(record, [{'title': 'Доставка товаров', 'content': 'Доставляем почтой.'}]).status_code, 302)
        draft = AIKnowledge.objects.get(status='pending')
        self.assertEqual(self.client.post('/app/ai', {'operation': 'knowledge', 'version': record.version,
            'entry_id': draft.pk, 'entry_version': draft.version, 'kind': 'faq', 'title': draft.title,
            'content': 'Отправляем почтой.', 'entry_enabled': 'on'}).status_code, 302)
        self.assertEqual(AIJob.objects.get().status, 'pending')
        record.refresh_from_db()
        self.assertEqual(record.version, 1)

    @patch('cards.ai_assistant.get_provider')
    def test_only_confirmed_records_get_indexed_and_index_errors_are_visible(self, provider):
        record = self.assistant()
        draft = AIKnowledge.objects.create(workspace=self.workspace, title='FAQ', content='Ответ', kind='faq', status='pending')
        self.assertEqual(index_entry(draft), 0)
        provider.assert_not_called()
        self.assertEqual(self.review(record, draft, reviewed='').status_code, 422)
        self.assertEqual(self.review(record, draft).status_code, 302)
        draft.refresh_from_db()
        provider.return_value.generate_embedding.side_effect = AIUnavailable()
        with self.assertRaises(AIUnavailable):
            index_entry(draft)
        draft.refresh_from_db()
        self.assertTrue(draft.index_error)
        self.assertIsNotNone(draft.retry_index_at)
        self.assertEqual(self.client.get('/app/ai').context['knowledge_stats']['errors'], 1)
        provider.return_value.generate_embedding.side_effect = None
        provider.return_value.generate_embedding.return_value = [1., 2.]
        self.assertEqual(index_entry(draft), 1)
        draft.refresh_from_db()
        self.assertFalse(draft.index_error)
        self.assertEqual(draft.embedding, [1., 2.])

    def test_merge_requires_review_preserves_proposal_and_does_not_broaden_scope(self):
        record = self.assistant()
        target = AIKnowledge.objects.get()
        draft = AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title=target.title, content='Цена 2000.', status='pending')
        response = self.review(record, draft, 'merge', merge_target=target.pk, merged_content='Цена 2000 рублей.')
        self.assertEqual(response.status_code, 302)
        target.refresh_from_db()
        draft.refresh_from_db()
        self.assertEqual(target.content, 'Цена 2000 рублей.')
        self.assertEqual(draft.status, 'rejected')
        self.assertEqual(draft.content, 'Цена 2000.')
        self.assertEqual(AIKnowledge.objects.count(), 2)
        record.refresh_from_db()
        draft.status, draft.scope_all = 'pending', False
        draft.save()
        draft.assigned_cards.add(self.card)
        response = self.review(record, draft, 'merge', merge_target=target.pk, merged_content='Закрытая цена')
        self.assertEqual(response.status_code, 422)
        self.assertEqual(AIKnowledge.objects.get(pk=target.pk).content, target.content)

    def test_foreign_scopes_and_records_cannot_be_imported_or_reviewed(self):
        from accounts.models import User
        from workspaces.models import Workspace
        from cards.models import Card
        record = self.assistant()
        workspace = Workspace.objects.create(owner=User.objects.create_user('kb-foreign@example.test', 'password'))
        card = Card.objects.create(workspace=workspace)
        foreign = AIKnowledge.objects.create(workspace=workspace, kind='faq', title='Секрет', content='Другой аккаунт', status='pending')
        self.assertEqual(self.review(record, foreign).status_code, 404)
        self.assertEqual(self.import_rows(record, [{'title': 'Чужая карточка', 'content': 'Ответ', 'scope_all': False,
                                                  'assigned_cards': [str(card.pk)]}]).status_code, 422)
        self.assertNotContains(self.client.get('/app/ai/knowledge/export'), 'Другой аккаунт')
        self.assertEqual(Client().get('/app/ai/knowledge/export').status_code, 302)

    @patch('cards.ai_assistant.get_provider')
    def test_private_context_unapproved_and_other_card_facts_never_enter_client_prompt(self, provider):
        record = self.assistant()
        record.config['business'] = 'Компания консультирует клиентов.'
        other = create_card(self.owner)
        for visibility in ('owner', 'forbidden', 'context'):
            AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title='Сколько стоит обучение?', content='СЕКРЕТ ' + visibility, visibility=visibility)
        AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title='Сколько стоит обучение?', content='СЕКРЕТ ЧЕРНОВИКА', status='pending')
        scoped = AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title='Сколько стоит обучение?', content='СЕКРЕТ ДРУГОЙ ВИЗИТКИ', scope_all=False)
        scoped.assigned_cards.add(other)
        provider.return_value.generate_response.return_value = '1000 рублей'
        answer_question(self.workspace, record.config, 'Сколько стоит обучение?', card=self.card)
        prompt = json.dumps(provider.return_value.generate_response.call_args.args[0], ensure_ascii=False)
        self.assertNotIn('СЕКРЕТ', prompt)
        self.assertIn('1000 рублей', prompt)

    def test_exact_code_does_not_match_word_fragment_and_alias_precedes_semantic_search(self):
        self.assistant()
        code = AIKnowledge.objects.create(workspace=self.workspace, kind='keyword', title='Код', content='Ответ по коду', keywords=['КАР'])
        from unittest.mock import Mock
        provider = Mock()
        entries, known = retrieve(self.workspace, 'КАР', provider, self.card)
        self.assertEqual(entries[0].pk, code.pk)
        self.assertTrue(known)
        entries, _ = retrieve(self.workspace, 'Карго', provider, self.card)
        self.assertNotIn(code.pk, [e.pk for e in entries])
        faq = AIKnowledge.objects.get(kind='faq')
        faq.alternatives = ['Какая цена курса?']
        faq.save()
        entries, known = retrieve(self.workspace, 'Какая цена курса?', provider, self.card)
        self.assertTrue(known)
        self.assertEqual(entries[0].pk, faq.pk)
        provider.generate_embedding.assert_not_called()

    def test_direct_visibility_and_contact_link_material_disclosure(self):
        self.assistant()
        private = AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title='Адрес склада?',
            content='Казань', visibility='direct')
        self.assertNotIn(private.pk, [e.pk for e in client_entries(self.workspace, 'Где офис?', self.card)])
        self.assertIn(private.pk, [e.pk for e in client_entries(self.workspace, 'Адрес склада?', self.card)])
        entry = AIKnowledge.objects.create(workspace=self.workspace, kind='contacts', title='Контакты',
            content='https://example.test/ +7 (999) 123-45-67 mail@example.test', link_policy='deny', contact_policy='deny')
        redacted = next(e for e in client_entries(self.workspace, 'Контакты', self.card) if e.pk == entry.pk)
        self.assertNotIn('example.test', redacted.content)
        self.assertNotIn('999', redacted.content)
        entry.is_paid_material, entry.material_policy = True, 'deny'
        entry.save()
        self.assertNotIn(entry.pk, [e.pk for e in client_entries(self.workspace, 'Контакты', self.card)])

    @patch('cards.ai_assistant.get_provider')
    def test_scoped_knowledge_cannot_return_through_history_from_another_card(self, provider):
        self.assistant()
        scoped = AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title='Личная цена?', content='СЕКРЕТ ПЕРВОЙ ВИЗИТКИ', scope_all=False)
        scoped.assigned_cards.add(self.card)
        provider.return_value.generate_response.return_value = 'СЕКРЕТ ПЕРВОЙ ВИЗИТКИ'
        self.send('Личная цена?')
        process_one()
        other = create_card(self.owner)
        publish_card(self.owner, other.pk, other.draft_version)
        self.post(f'/c/{other.public_id}/chat', {'message': 'Сколько стоит обучение?', 'requestId': str(uuid.uuid4())}, self.visitor)
        provider.return_value.generate_response.return_value = '1000 рублей'
        process_one()
        prompt = json.dumps(provider.return_value.generate_response.call_args.args[0], ensure_ascii=False)
        self.assertNotIn('СЕКРЕТ', prompt)

    @patch('cards.ai_training.get_provider')
    def test_text_analysis_is_background_and_outputs_only_pending_grounded_proposals(self, provider):
        record = self.assistant()
        quote = 'Доставка стоит 500 рублей.'
        response = self.client.post('/app/ai', {'operation': 'analyze_text', 'version': record.version, 'training_text': quote})
        self.assertEqual(response.status_code, 302)
        provider.return_value.generate_response.assert_not_called()
        provider.return_value.generate_response.return_value = self.model_result(quote)
        self.assertTrue(process_training_one())
        task = AIKnowledgeTraining.objects.get()
        self.assertEqual(task.status, 'done')
        draft = task.proposals.get()
        self.assertEqual(draft.status, 'pending')
        self.assertEqual(draft.evidence, quote)
        self.assertEqual(draft.embedding, [])
        kwargs = provider.return_value.generate_response.call_args.kwargs
        self.assertTrue(kwargs['background'])
        self.assertEqual(kwargs['max_output_tokens'], 512)
        progress = self.client.get('/app/ai/knowledge/progress').json()['tasks'][0]
        self.assertEqual(progress['progress'], 100)
        self.assertNotIn(quote, json.dumps(progress, ensure_ascii=False))

    @patch('cards.ai_training.get_provider')
    def test_invalid_evidence_and_invented_price_do_not_create_proposals(self, provider):
        self.assistant()
        task = AIKnowledgeTraining.objects.create(workspace=self.workspace, source='Текст', chunks=['Доставка стоит 500 рублей.'])
        provider.return_value.generate_response.return_value = self.model_result('Несуществующая цитата')
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.cursor, 0)
        self.assertTrue(task.error)
        self.assertFalse(task.proposals.exists())
        task.retry_at = timezone.now() - timedelta(seconds=1)
        task.save()
        provider.return_value.generate_response.return_value = self.model_result('Доставка стоит 500 рублей.', content='Доставка стоит 900 рублей.')
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'failed')
        self.assertFalse(task.proposals.exists())

    @patch('cards.ai_training.get_provider')
    def test_training_accepts_whitespace_changes_and_keeps_original_quote(self, provider):
        self.assistant()
        source = 'Доставка\nстоит 500\u00a0рублей.'
        task = AIKnowledgeTraining.objects.create(workspace=self.workspace, source='Текст', chunks=[source])
        provider.return_value.generate_response.return_value = self.model_result('Доставка стоит 500 рублей.')
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'done')
        self.assertEqual(task.proposals.get().evidence, source)

    @patch('cards.ai_training.get_provider')
    def test_training_resolves_numbered_fragments_to_original_text(self, provider):
        self.assistant()
        source = 'Мы работаем онлайн.\nДоставка стоит 500 рублей. Самовывоз бесплатный.'
        task = AIKnowledgeTraining.objects.create(workspace=self.workspace, source='Текст', chunks=[source])
        provider.return_value.generate_response.return_value = self.model_result(
            'Цитата с ошибкой модели', evidence_ids=[2, 3], content='Доставка 500 рублей. Самовывоз бесплатный.')
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'done')
        entry = task.proposals.get()
        self.assertEqual(entry.evidence, 'Доставка стоит 500 рублей.\nСамовывоз бесплатный.')
        self.assertFalse(entry.enabled)
        prompt = provider.return_value.generate_response.call_args.args[0][1]['content']
        fragments = json.loads(prompt.removeprefix('SOURCE:\n'))
        self.assertEqual(fragments[1], {'id': 2, 'text': 'Доставка стоит 500 рублей.'})

    def test_numbered_evidence_rejects_bad_ids_and_numbers_from_other_fragments(self):
        from cards.ai_training import _proposal
        self.assistant()
        source = 'Самовывоз бесплатный. Доставка стоит 500 рублей.'
        for ids in [[], [0], [3], [True], ['1'], [1, 1], [2, 1], None]:
            row = json.loads(self.model_result(source, evidence_ids=ids))['records'][0]
            with self.subTest(ids=ids), self.assertRaises(ValidationError):
                _proposal(row, source, self.workspace)
        row = json.loads(self.model_result(source, evidence_ids=[1], content='Цена 500 рублей.'))['records'][0]
        with self.assertRaises(ValidationError):
            _proposal(row, source, self.workspace)

    @patch('cards.ai_training.get_provider')
    def test_invalid_proposal_does_not_discard_valid_sibling(self, provider):
        self.assistant()
        source = 'Доставка стоит 500 рублей.'
        task = AIKnowledgeTraining.objects.create(workspace=self.workspace, source='Текст', chunks=[source])
        output = json.loads(self.model_result(source))
        invalid = dict(output['records'][0], evidence='Доставка бесплатная.')
        output['records'].insert(0, invalid)
        provider.return_value.generate_response.return_value = json.dumps(output)
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'done')
        self.assertEqual(task.proposals.count(), 1)
        self.assertTrue(task.warnings)
        self.assertFalse(task.proposals.get().enabled)

    @patch('cards.ai_training.get_provider')
    def test_retry_asks_for_one_verbatim_supported_record(self, provider):
        self.assistant()
        source = 'Доставка стоит 500 рублей.'
        task = AIKnowledgeTraining.objects.create(workspace=self.workspace, source='Текст', chunks=[source])
        provider.return_value.generate_response.return_value = self.model_result('Доставка бесплатная.')
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.cursor, 0)
        task.retry_at = timezone.now() - timedelta(seconds=1)
        task.save()
        provider.return_value.generate_response.return_value = self.model_result(source)
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'done')
        self.assertIn('at most ONE record', provider.return_value.generate_response.call_args.args[0][0]['content'])
        self.assertIs(provider.return_value.generate_response.call_args.kwargs['json_mode'], True)

    @patch('cards.ai_training.get_provider')
    def test_chat_has_priority_over_training_and_semaphore_enforces_it(self, provider):
        self.assistant()
        AIKnowledgeTraining.objects.create(workspace=self.workspace, source='Текст', chunks=['Фактические данные.'])
        self.send('Сколько стоит обучение?')
        self.assertFalse(process_training_one())
        provider.assert_not_called()
        with self.assertRaises(AIBusy):
            with request_slot(background=True):
                self.fail('Background request should wait')
        self.assertFalse(AIRequestLease.objects.exists())
        with request_slot():
            self.assertEqual(AIRequestLease.objects.count(), 1)

    @patch('cards.ai_training.get_provider')
    def test_field_errors_are_specific_and_retry_uses_stricter_schema(self, provider):
        self.assistant()
        source = 'Доставка стоит 500 рублей.'
        task = AIKnowledgeTraining.objects.create(workspace=self.workspace, source='Текст', chunks=[source])
        provider.return_value.generate_response.return_value = self.model_result(source, title='', kind='secret-model-value')
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.cursor, 0)
        self.assertIn('Название: обязательное поле', task.error)
        self.assertIn('Тип записи: недопустимое значение', task.error)
        self.assertNotIn('secret-model-value', task.error)
        self.assertFalse(task.proposals.exists())
        schema = provider.return_value.generate_response.call_args.kwargs['response_schema']
        item = schema['properties']['records']['items']
        self.assertIn('title', item['required'])
        self.assertEqual(item['properties']['title']['minLength'], 1)
        self.assertNotIn('secret-model-value', item['properties']['kind']['enum'])
        self.assertEqual(item['properties']['evidence_ids']['items']['maximum'], 1)
        task.retry_at = timezone.now() - timedelta(seconds=1)
        task.save()
        provider.return_value.generate_response.return_value = self.model_result(source, evidence_ids=[1])
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'done')
        self.assertEqual(task.proposals.count(), 1)
        call = provider.return_value.generate_response.call_args
        self.assertEqual(call.kwargs['response_schema']['properties']['records']['maxItems'], 1)
        self.assertIn('Название: обязательное поле', call.args[0][0]['content'])

    def test_model_fields_cannot_be_coerced_from_null_numbers_or_containers(self):
        from cards.ai_training import _proposal
        self.assistant()
        source = 'Доставка стоит 500 рублей.'
        for field in ('kind', 'category', 'title', 'question'):
            for value in (None, 42, [], {}):
                row = json.loads(self.model_result(source, **{field: value}))['records'][0]
                with self.subTest(field=field, value=value), self.assertRaises(ValidationError):
                    _proposal(row, source, self.workspace)

    @patch('cards.ai_training.get_provider')
    def test_stop_during_analysis_discards_late_result_and_resume_preserves_progress(self, provider):
        record = self.assistant()
        quote = 'Доставка стоит 500 рублей.'
        task = AIKnowledgeTraining.objects.create(workspace=self.workspace, source='Текст', chunks=[quote, quote])
        provider.return_value.generate_response.return_value = self.model_result(quote)
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.cursor, 1)
        def stop(messages, **kwargs):
            response = self.client.post('/app/ai', {'operation': 'training_stop', 'version': record.version, 'training_id': task.pk})
            self.assertEqual(response.status_code, 302)
            return self.model_result(quote)
        provider.return_value.generate_response.side_effect = stop
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'stopped')
        self.assertEqual(task.cursor, 1)
        self.assertEqual(task.proposals.count(), 1)
        response = self.client.post('/app/ai', {'operation': 'training_retry', 'version': record.version, 'training_id': task.pk})
        self.assertEqual(response.status_code, 302)
        provider.return_value.generate_response.side_effect = None
        process_training_one()
        task.refresh_from_db()
        self.assertEqual(task.status, 'done')
        self.assertEqual(task.proposals.count(), 2)

    def test_search_categories_statistics_and_export_roundtrip(self):
        record = self.assistant()
        original = AIKnowledge.objects.get()
        original.category, original.question, original.alternatives = 'Учеба', original.title, ['Цена курса?']
        original.save()
        page = self.client.get('/app/ai', {'q': 'обучение', 'category': 'Учеба'})
        self.assertEqual(page.context['knowledge_stats']['total'], 1)
        self.assertEqual(page.context['knowledge_page'].paginator.count, 1)
        exported = self.client.get('/app/ai/knowledge/export').json()
        self.assertEqual(exported['entries'][0]['alternatives'], ['Цена курса?'])
        self.assertEqual(self.import_rows(record, exported).status_code, 302)
        self.assertEqual(AIKnowledge.objects.get(status='pending').duplicate_of_id, original.pk)

    def test_chunks_are_bounded_and_keep_entire_source(self):
        text = '\n'.join(f'Самостоятельный факт номер {i} о товарах и услугах.' for i in range(100))
        chunks = split_text(text)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk.encode()) <= 1000 for chunk in chunks))
        for line in text.splitlines():
            self.assertTrue(any(line in chunk for chunk in chunks))
        with self.assertRaises(ValidationError):
            split_text('а' * 31000)

    def test_deleting_restricted_record_does_not_restore_old_sensitive_history(self):
        from cards.ai_knowledge_access import restricted_history
        record = self.assistant()
        private = AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title='Закрыто', content='Секрет', visibility='owner')
        self.assertTrue(restricted_history(self.workspace))
        private.delete()
        record.refresh_from_db()
        self.assertTrue(record.protect_history)
        self.assertTrue(restricted_history(self.workspace))

    def test_database_never_allows_enabling_a_draft_even_through_bulk_update(self):
        from django.db import IntegrityError, transaction
        self.assistant()
        draft = AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title='Черновик', content='Ответ', status='pending')
        with self.assertRaises(IntegrityError), transaction.atomic():
            AIKnowledge.objects.filter(pk=draft.pk).update(enabled=True)

    def test_disabled_import_remains_disabled_after_confirmation(self):
        record = self.assistant()
        self.assertEqual(self.import_rows(record, [{'title': 'Выключено', 'content': 'Ответ', 'enabled': False}]).status_code, 302)
        draft = AIKnowledge.objects.get(status='pending')
        self.assertEqual(self.review(record, draft).status_code, 302)
        draft.refresh_from_db()
        self.assertEqual(draft.status, 'approved')
        self.assertFalse(draft.enabled)

    @override_settings(AI_CONTEXT_SIZE=2048)
    @patch('cards.ai_training.get_provider')
    def test_analysis_prompt_and_output_reserve_fit_small_context(self, provider):
        from cards.ai_training import analyze_chunk
        self.assistant()
        chunk = split_text('Информация о товарах и услугах. ' * 100)[0]
        provider.return_value.generate_response.return_value = '{"records":[],"warnings":[]}'
        analyze_chunk(chunk, self.workspace)
        call = provider.return_value.generate_response.call_args
        cost = sum(len(m['content'].encode()) + 32 for m in call.args[0]) + call.kwargs['max_output_tokens'] + 256
        self.assertLessEqual(cost, 2048)

    def test_confirm_all_includes_all_pages_of_the_filtered_import(self):
        record = self.assistant()
        for i in range(30):
            AIKnowledge.objects.create(workspace=self.workspace, kind='faq', title=f'Вопрос {i}', content=f'Факт {i}', status='pending')
        page = self.client.get('/app/ai', {'status': 'pending'})
        self.assertEqual(len(page.context['knowledge_page']), 25)
        self.assertEqual(page.context['knowledge_pending_filtered'], 30)
        self.assertEqual(self.bulk(record, page, 'approve_all').status_code, 302)
        self.assertFalse(AIKnowledge.objects.filter(status='pending').exists())
