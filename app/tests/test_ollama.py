from contextlib import nullcontext
import json
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, override_settings

from cards.chat_models import default_chatbot
from cards.chatbot import RICH_PREFIX, validate_chatbot
from cards.ai_provider import AIUnavailable, AIBusy, AIResponseTruncated, OllamaProvider, get_provider, request_slot


@override_settings(AI_ENABLED=True, AI_BASE_URL='http://private-ai:11434', AI_CHAT_MODEL='qwen3:4b-instruct',
                   AI_EMBEDDING_MODEL='bge-m3', AI_API_KEY='test-secret', AI_REQUEST_TIMEOUT=60,
                   AI_CONNECT_TIMEOUT=5, AI_CONTEXT_SIZE=4096, AI_MAX_OUTPUT_TOKENS=150, AI_TEMPERATURE=.2)
class OllamaTests(SimpleTestCase):
    def setUp(self):
        self.slot = patch('cards.ai_provider.request_slot', side_effect=lambda: nullcontext())
        self.slot.start()
        self.addCleanup(self.slot.stop)
        self.transport = patch('cards.ai_provider.http.client.HTTPConnection')
        self.connection = self.transport.start().return_value
        self.addCleanup(self.transport.stop)
        self.response = self.connection.getresponse.return_value
        self.response.status = 200
        self.response.isclosed.return_value = False

    def reply(self, data):
        self.response.read1.side_effect = [json.dumps(data).encode(), b'']

    def test_chat_options_timeouts_and_untrusted_output(self):
        self.reply({'done': True, 'message': {'content': RICH_PREFIX + '<script>x</script>'}})
        messages = [{'role': 'user', 'content': 'Вопрос'}]
        answer = get_provider().generate_response(messages)
        args, kwargs = self.connection.request.call_args
        self.assertEqual(args, ('POST', '/api/chat'))
        body = json.loads(kwargs['body'])
        self.assertEqual(body['model'], 'qwen3:4b-instruct')
        self.assertEqual(body['options'], {'temperature': .2, 'num_ctx': 4096, 'num_predict': 150})
        self.assertEqual(body['messages'], messages)
        self.assertFalse(body['stream'])
        self.assertEqual(kwargs['headers']['Authorization'], 'Bearer test-secret')
        self.assertFalse(answer.startswith(RICH_PREFIX))
        self.connection.close.assert_called_once()

    def test_models_health_status_and_embeddings(self):
        provider = get_provider()
        self.reply({'models': [{'name': 'qwen3:4b-instruct'}, {'name': 'bge-m3'}]})
        self.assertTrue(provider.health_check()['chat_model'])
        self.assertEqual(self.connection.request.call_args.args, ('GET', '/api/tags'))
        self.reply({'models': []})
        self.assertEqual(provider.get_model_status(), [])
        self.assertEqual(self.connection.request.call_args.args, ('GET', '/api/ps'))
        self.reply({'embeddings': [[.1, .2, .3]]})
        self.assertEqual(provider.generate_embedding('текст'), [.1, .2, .3])
        self.assertEqual(self.connection.request.call_args.args, ('POST', '/api/embed'))

    def test_analysis_token_limit_does_not_change_default_chat_limit(self):
        self.reply({'done': True, 'message': {'content': '{"records":[]}'}})
        get_provider().generate_response([], max_output_tokens=512)
        body = json.loads(self.connection.request.call_args.kwargs['body'])
        self.assertEqual(body['options']['num_predict'], 512)
        self.reply({'done': True, 'message': {'content': 'Ответ'}})
        get_provider().generate_response([])
        self.assertEqual(json.loads(self.connection.request.call_args.kwargs['body'])['options']['num_predict'], 150)

    def test_training_json_mode_disables_thinking_and_keeps_complete_json(self):
        output = json.dumps({'records': [], 'warnings': ['я' * 4100]}, ensure_ascii=False)
        self.reply({'done': True, 'done_reason': 'stop', 'message': {'content': output}})
        self.assertEqual(get_provider().generate_response([], json_mode=True, max_output_tokens=512), output)
        body = json.loads(self.connection.request.call_args.kwargs['body'])
        self.assertEqual(body['format'], 'json')
        self.assertIs(body['think'], False)
        self.assertEqual(body['options']['temperature'], 0)
        self.reply({'done': True, 'message': {'content': 'Ответ'}})
        get_provider().generate_response([])
        body = json.loads(self.connection.request.call_args.kwargs['body'])
        self.assertNotIn('format', body)
        self.assertNotIn('think', body)
        self.assertEqual(body['options']['temperature'], .2)

    def test_truncated_json_is_rejected_even_when_ollama_reports_done(self):
        self.reply({'done': True, 'done_reason': 'length', 'message': {'content': '{"records":['}})
        with self.assertRaises(AIResponseTruncated):
            get_provider().generate_response([], json_mode=True)

    def test_schema_is_sent_to_ollama_with_structured_response_guards(self):
        schema = {'type': 'object', 'properties': {'records': {'type': 'array'}}, 'required': ['records']}
        self.reply({'done': True, 'message': {'content': '{"records":[]}'}})
        get_provider().generate_response([], response_schema=schema)
        body = json.loads(self.connection.request.call_args.kwargs['body'])
        self.assertEqual(body['format'], schema)
        self.assertIs(body['think'], False)
        self.assertEqual(body['options']['temperature'], 0)
        self.reply({'done': True, 'done_reason': 'length', 'message': {'content': '{"records":['}})
        with self.assertRaises(AIResponseTruncated):
            get_provider().generate_response([], response_schema=schema)

    def test_bad_json_api_errors_redirect_and_empty_output(self):
        for data in [{}, [], None, {'error': 'internal secret'},
                     {'done': True, 'message': {'content': RICH_PREFIX}},
                     {'done': True, 'message': {'content': ''}}]:
            self.reply(data)
            with self.assertRaises(AIUnavailable):
                get_provider().generate_response([])
        self.response.read1.side_effect = [b'not-json', b'']
        with self.assertRaises(AIUnavailable):
            get_provider().list_models()
        self.response.status = 302
        with self.assertRaises(AIUnavailable):
            get_provider().list_models()

    def test_embedding_validation(self):
        for vector in [[], [0, 0], [True], [float('nan')], [float('inf')], ['x']]:
            self.reply({'embeddings': [vector]})
            with self.assertRaises(AIUnavailable):
                get_provider().generate_embedding('текст')

    def test_network_failure_is_generic_and_closes_connection(self):
        self.connection.connect.side_effect = TimeoutError('private address')
        with self.assertRaisesMessage(AIUnavailable, 'ИИ недоступен'):
            get_provider().list_models()
        self.connection.close.assert_called_once()

    @override_settings(AI_ENABLED=False)
    def test_global_switch_prevents_all_connections(self):
        with self.assertRaises(AIUnavailable):
            get_provider()
        with self.assertRaises(AIUnavailable):
            OllamaProvider().list_models()
        self.connection.connect.assert_not_called()

    def test_old_configs_and_invalid_ai_settings(self):
        self.assertFalse(validate_chatbot(default_chatbot())['ai']['enabled'])
        for ai in [None, {'enabled': 'yes'}, {'enabled': True, 'prompt': 'x' * 6001}]:
            bot = default_chatbot()
            bot['ai'] = ai
            with self.assertRaises(ValidationError):
                validate_chatbot(bot)


class OllamaHTTPTests(SimpleTestCase):
    def test_real_http_content_length_and_connection_close(self):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from threading import Thread
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers['Content-Length']))
                data = json.dumps({'done': True, 'message': {'content': 'Реальный HTTP-ответ'}}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with override_settings(AI_ENABLED=True, AI_BASE_URL=f'http://127.0.0.1:{server.server_port}'):
                with patch('cards.ai_provider.request_slot', side_effect=lambda: nullcontext()):
                    self.assertEqual(get_provider().generate_response([]), 'Реальный HTTP-ответ')
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


class SemaphoreTests(TestCase):
    @override_settings(AI_MAX_CONCURRENT_REQUESTS=1)
    def test_shared_slots_release_and_expiry(self):
        from datetime import timedelta
        from django.utils import timezone
        from cards.ai_models import AIRequestLease
        with request_slot():
            with self.assertRaises(AIBusy):
                with request_slot():
                    self.fail('second slot acquired')
        self.assertEqual(AIRequestLease.objects.count(), 0)
        AIRequestLease.objects.create(expires_at=timezone.now() - timedelta(seconds=1))
        with request_slot():
            self.assertEqual(AIRequestLease.objects.count(), 1)
        self.assertEqual(AIRequestLease.objects.count(), 0)
