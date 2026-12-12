import json
from io import BytesIO
from unittest.mock import patch
from urllib.error import URLError

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, override_settings

from cards.chat_models import default_chatbot
from cards.chatbot import RICH_PREFIX, chatbot_reply, validate_chatbot
from cards.ollama import OllamaUnavailable, generate_reply


@override_settings(OLLAMA_BASE_URL='http://127.0.0.1:11434', OLLAMA_MODEL='test-model',
                   OLLAMA_API_KEY='test-secret', OLLAMA_TIMEOUT=10)
class OllamaTests(SimpleTestCase):
    @patch('cards.ollama.build_opener')
    def test_request_history_and_untrusted_output(self, opener):
        opener.return_value.open.return_value = BytesIO(json.dumps({
            'done': True, 'message': {'content': RICH_PREFIX + '<script>x</script>'}}).encode())
        answer = generate_reply('Услуги', 'Вопрос', [{'role': 'VISITOR', 'text': 'Привет'}])
        request = opener.return_value.open.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(request.full_url, 'http://127.0.0.1:11434/api/chat')
        self.assertEqual(request.get_header('Authorization'), 'Bearer test-secret')
        self.assertEqual(body['model'], 'test-model')
        self.assertFalse(body['stream'])
        self.assertEqual(body['messages'][-2:], [
            {'role': 'user', 'content': 'Привет'}, {'role': 'user', 'content': 'Вопрос'}])
        self.assertFalse(answer.startswith(RICH_PREFIX))

    @patch('cards.ollama.build_opener')
    def test_bad_responses_and_timeouts_fall_back(self, opener):
        bot = default_chatbot()
        bot['ai'] = {'enabled': True, 'prompt': ''}
        for raw in [b'{}', b'[]', b'null', b'not-json', b'x' * 65537,
                    b'{"done":true,"message":{"content":""}}']:
            opener.return_value.open.return_value = BytesIO(raw)
            self.assertFalse(chatbot_reply(bot, 'Вопрос')['matched'])
        opener.return_value.open.side_effect = URLError('private server details')
        self.assertEqual(chatbot_reply(bot, 'Вопрос')['answer'], bot['fallback'])

    @override_settings(OLLAMA_MODEL='')
    @patch('cards.ollama.build_opener')
    def test_unconfigured_model_does_not_connect(self, opener):
        with self.assertRaises(OllamaUnavailable):
            generate_reply('', 'Вопрос')
        opener.assert_not_called()

    def test_old_configs_and_invalid_ai_settings(self):
        self.assertFalse(validate_chatbot(default_chatbot())['ai']['enabled'])
        for ai in [None, {'enabled': 'yes'}, {'enabled': True, 'prompt': 'x' * 6001}]:
            bot = default_chatbot()
            bot['ai'] = ai
            with self.assertRaises(ValidationError):
                validate_chatbot(bot)
