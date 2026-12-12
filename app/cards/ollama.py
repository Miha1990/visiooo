"""Bounded, server-side Ollama chat requests. No credentials in public responses."""
import json
from http.client import HTTPException
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from django.conf import settings


class OllamaUnavailable(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def generate_reply(prompt, message, history=()):
    base = settings.OLLAMA_BASE_URL
    try:
        url = urlsplit(base)
        if (url.scheme not in ('http', 'https') or not url.hostname or url.username
                or url.password or url.query or url.fragment or not settings.OLLAMA_MODEL):
            raise OllamaUnavailable()
        messages = [{'role': 'system', 'content': (
            'Ты помощник владельца визитки. Отвечай кратко на языке посетителя обычным текстом. '
            'Используй сведения из инструкции. Не выдумывай цены, условия и факты. '
            'Если сведений нет, предложи обратиться к владельцу.\n' + prompt)}]
        for item in list(history)[-12:]:
            if item['role'] in ('VISITOR', 'BOT'):
                messages.append({'role': 'user' if item['role'] == 'VISITOR' else 'assistant',
                                 'content': item['text'][:4000]})
        messages.append({'role': 'user', 'content': message})
        body = json.dumps({'model': settings.OLLAMA_MODEL, 'messages': messages,
                           'stream': False, 'options': {'num_predict': 700}}).encode('utf-8')
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
        if settings.OLLAMA_API_KEY:
            headers['Authorization'] = 'Bearer ' + settings.OLLAMA_API_KEY
        request = Request(base + '/api/chat', data=body, headers=headers, method='POST')
        # Ignore ambient proxies and redirects so API credentials stay at the configured host.
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=settings.OLLAMA_TIMEOUT) as response:
            raw = response.read(65537)
        if len(raw) > 65536:
            raise OllamaUnavailable()
        data = json.loads(raw)
        answer = data['message']['content']
        if (data.get('error') or data.get('done') is not True or not isinstance(answer, str)
                or not answer.strip() or '\x00' in answer):
            raise OllamaUnavailable()
        # Never let model output select the rich HTML renderer.
        answer = answer.strip().replace('<!--spch-rich-v1-->', '').strip()[:4000]
        if not answer:
            raise OllamaUnavailable()
        return answer
    except (OSError, URLError, HTTPException, ValueError, KeyError, TypeError) as error:
        raise OllamaUnavailable() from error
