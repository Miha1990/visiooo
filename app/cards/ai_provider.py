"""Provider contract and bounded direct HTTP transport for the private AI server."""
from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import timedelta
import http.client
import json
import math
import time
from urllib.parse import urlsplit

from django.conf import settings
from django.db import transaction
from django.utils import timezone


class AIUnavailable(Exception):
    pass


class AIBusy(AIUnavailable):
    pass


class AIResponseTruncated(AIUnavailable):
    pass


@contextmanager
def request_slot(*, background=False):
    from .ai_models import AIRequestControl, AIRequestLease, AIJob
    with transaction.atomic():
        control, _ = AIRequestControl.objects.get_or_create(pk=1)
        AIRequestControl.objects.select_for_update().get(pk=control.pk)
        if background and AIJob.objects.filter(status__in=['pending', 'running']).exists():
            raise AIBusy('Приоритет у сообщений посетителей')
        AIRequestLease.objects.filter(expires_at__lte=timezone.now()).delete()
        if AIRequestLease.objects.count() >= settings.AI_MAX_CONCURRENT_REQUESTS:
            raise AIBusy('ИИ занят')
        lease = AIRequestLease.objects.create(expires_at=timezone.now() + timedelta(
            seconds=settings.AI_REQUEST_TIMEOUT + settings.AI_CONNECT_TIMEOUT + 15))
    try:
        yield
    finally:
        AIRequestLease.objects.filter(pk=lease.pk).delete()


class AIProvider(ABC):
    @abstractmethod
    def health_check(self): ...

    @abstractmethod
    def generate_response(self, messages, *, max_output_tokens=None, background=False, json_mode=False, response_schema=None): ...

    @abstractmethod
    def generate_embedding(self, text, *, background=False): ...

    @abstractmethod
    def list_models(self): ...

    @abstractmethod
    def get_model_status(self): ...


class OllamaProvider(AIProvider):
    def _request(self, method, path, body=None, *, background=False):
        if not settings.AI_ENABLED:
            raise AIUnavailable('ИИ выключен')
        try:
            parsed = urlsplit(settings.AI_BASE_URL)
            if (parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username
                    or parsed.password or parsed.query or parsed.fragment):
                raise AIUnavailable('Некорректный адрес ИИ')
            connection_class = http.client.HTTPSConnection if parsed.scheme == 'https' else http.client.HTTPConnection
            connection = connection_class(parsed.hostname, parsed.port,
                timeout=min(settings.AI_CONNECT_TIMEOUT, settings.AI_REQUEST_TIMEOUT))
            duration = settings.AI_REQUEST_TIMEOUT if method == 'POST' else min(10, settings.AI_REQUEST_TIMEOUT)
            with request_slot(background=True) if background else request_slot():
                started = time.monotonic()
                try:
                    connection.connect()
                    socket = connection.sock
                    def remaining():
                        value = duration - (time.monotonic() - started)
                        if value <= 0:
                            raise AIUnavailable('Таймаут ИИ')
                        return value
                    socket.settimeout(remaining())
                    headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
                    if settings.AI_API_KEY:
                        headers['Authorization'] = 'Bearer ' + settings.AI_API_KEY
                    connection.request(method, parsed.path.rstrip('/') + path,
                        body=json.dumps(body).encode() if body is not None else None, headers=headers)
                    socket.settimeout(remaining())
                    response = connection.getresponse()
                    if response.status != 200:  # no redirects or forwarding credentials
                        raise AIUnavailable('Ошибка API ИИ')
                    chunks, size = [], 0
                    while True:
                        if response.isclosed():
                            break
                        socket.settimeout(remaining())
                        chunk = response.read1(min(65536, 1048577-size))
                        remaining()
                        if not chunk:
                            break
                        chunks.append(chunk)
                        size += len(chunk)
                        if size > 1048576:
                            raise AIUnavailable('Слишком большой ответ API')
                    data = json.loads(b''.join(chunks))
                    if not isinstance(data, dict) or data.get('error'):
                        raise AIUnavailable('Некорректный ответ API')
                    return data
                finally:
                    connection.close()
        except (OSError, http.client.HTTPException, ValueError, TypeError) as error:
            raise AIUnavailable('ИИ недоступен') from error

    def list_models(self):
        models = self._request('GET', '/api/tags').get('models')
        if not isinstance(models, list):
            raise AIUnavailable('Нет списка моделей')
        return models

    def get_model_status(self):
        models = self._request('GET', '/api/ps').get('models')
        if not isinstance(models, list):
            raise AIUnavailable('Нет статуса моделей')
        return models

    def health_check(self):
        models = self.list_models()
        names = {m.get('name') for m in models if isinstance(m, dict)}
        return {'available': True, 'chat_model': settings.AI_CHAT_MODEL in names,
                'embedding_model': settings.AI_EMBEDDING_MODEL in names}

    def generate_response(self, messages, *, max_output_tokens=None, background=False, json_mode=False, response_schema=None):
        structured = json_mode or response_schema is not None
        body = {
            'model': settings.AI_CHAT_MODEL, 'messages': messages, 'stream': False,
            'options': {'temperature': settings.AI_TEMPERATURE, 'num_ctx': settings.AI_CONTEXT_SIZE,
                        'num_predict': settings.AI_MAX_OUTPUT_TOKENS if max_output_tokens is None else max(16, min(1024, int(max_output_tokens)))}}
        if structured:
            body.update(format=response_schema if response_schema is not None else 'json', think=False)
            body['options']['temperature'] = 0
        data = self._request('POST', '/api/chat', body, background=background)
        if structured and data.get('done_reason') == 'length':
            raise AIResponseTruncated('Ответ модели превысил лимит длины. Повторите обработку.')
        message = data.get('message')
        text = message.get('content') if isinstance(message, dict) else None
        if data.get('done') is not True or not isinstance(text, str) or not text.strip() or '\x00' in text:
            raise AIUnavailable('Пустой ответ ИИ')
        if structured:
            # Never silently cut a structured response into invalid JSON.
            if len(text) > 16000:
                raise AIResponseTruncated('Слишком длинный JSON модели. Повторите обработку.')
            text = text.strip()
        else:
            text = text.replace('<!--spch-rich-v1-->', '').strip()[:4000]
        if not text:
            raise AIUnavailable('Пустой ответ ИИ')
        return text

    def generate_embedding(self, text, *, background=False):
        data = self._request('POST', '/api/embed', {
            'model': settings.AI_EMBEDDING_MODEL, 'input': text, 'truncate': False, 'keep_alive': '0'}, background=background)
        vectors = data.get('embeddings')
        if not isinstance(vectors, list) or len(vectors) != 1:
            raise AIUnavailable('Некорректный эмбеддинг')
        vector = vectors[0]
        if (not isinstance(vector, list) or not 1 <= len(vector) <= 8192
                or any(type(v) not in (int, float) or not math.isfinite(v) for v in vector)
                or not any(vector)):
            raise AIUnavailable('Некорректный эмбеддинг')
        return vector


def get_provider():
    if not settings.AI_ENABLED or settings.AI_PROVIDER != 'ollama':
        raise AIUnavailable('ИИ выключен или провайдер не поддерживается')
    return OllamaProvider()
