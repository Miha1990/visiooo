"""MAX identity validation and a bounded HTTPS client for user-requested cards."""
import hashlib
import hmac
import json
import logging
from pathlib import Path
import socket
import ssl
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener, HTTPSHandler

from django.conf import settings

logger = logging.getLogger(__name__)


class MaxError(Exception):
    def __init__(self, message, *, status=502, code='unavailable'):
        super().__init__(message)
        self.status = status
        self.code = code


def verified_user(raw):
    """Never accept a recipient from the request body or initDataUnsafe."""
    try:
        if not isinstance(raw, str) or not raw or len(raw) > 16384:
            raise ValueError
        pairs = parse_qsl(raw, keep_blank_values=True, strict_parsing=True, max_num_fields=30)
        data = dict(pairs)
        if len(data) != len(pairs):
            raise ValueError
        signature = data.pop('hash')
        secret = hmac.new(b'WebAppData', settings.MAX_BOT_TOKEN.encode(), hashlib.sha256).digest()
        check = '\n'.join(f'{key}={value}' for key, value in sorted(data.items()))
        expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError
        age = time.time() - int(data['auth_date'])
        if age < -30 or age > 3600:
            raise ValueError
        user = json.loads(data['user'])
        user_id = user['id']
        if type(user_id) is not int or not 0 < user_id < 2**63:
            raise ValueError
        return user_id
    except (ValueError, KeyError, TypeError, OverflowError):
        raise MaxError('Откройте визитку заново внутри MAX и повторите отправку.', status=403, code='invalid_session') from None


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def ssl_context():
    # Only the MAX client trusts this additional CA; payments and all other HTTPS
    # clients retain their system trust. Never fetch certificates during requests.
    context = ssl.create_default_context()
    bundled = Path(__file__).with_name('certs') / 'max-ca-bundle.crt'
    custom = settings.MAX_API_CA_BUNDLE
    if custom or bundled.is_file():
        try:
            context.load_verify_locations(cafile=str(custom or bundled))
        except (OSError, ssl.SSLError):
            logger.warning('MAX API certificate bundle is missing or invalid')
            raise MaxError('Не удалось загрузить сертификаты MAX. Обратитесь к владельцу сервиса.',
                           status=503, code='ca_bundle_invalid') from None
    return context


def network_error(error):
    reason = error.reason if isinstance(error, URLError) else error
    if isinstance(reason, ssl.SSLCertVerificationError):
        logger.warning('MAX API TLS certificate verification failed')
        return MaxError('Сервер не доверяет сертификату MAX. Обратитесь к владельцу сервиса.',
                        status=503, code='tls_certificate')
    if isinstance(reason, (TimeoutError, socket.timeout)):
        logger.warning('MAX API connection timed out')
        return MaxError('MAX не ответил вовремя. Повторите попытку позже.', status=504, code='max_timeout')
    logger.warning('MAX API connection failed')
    return MaxError('Нет соединения с MAX. Повторите попытку позже.', status=503, code='max_connection')


def send_card(user_id, card):
    """Prepare in the authenticated user's bot dialog, never in an arbitrary chat."""
    content = card.published_revision.content
    button = {'type': 'open_app', 'text': 'Открыть визитку',
              'web_app': settings.MAX_BOT_USERNAME, 'payload': f'card_{card.pk.hex}'}
    payload = {'text': str(content.get('name') or 'Визитка'), 'notify': False,
               'attachments': [
                   {'type': 'image', 'payload': {'url': f'{settings.PUBLIC_BASE_URL}/max/cards/{card.pk}/preview.png?revision={card.published_revision_id}'}},
                   {'type': 'inline_keyboard', 'payload': {'buttons': [[button]]}},
               ]}
    request = Request('https://platform-api2.max.ru/messages?' + urlencode({'user_id': user_id}),
                      data=json.dumps(payload, ensure_ascii=False).encode(), method='POST',
                      headers={'Authorization': settings.MAX_BOT_TOKEN, 'Content-Type': 'application/json'})
    try:
        context = ssl_context()
        with build_opener(NoRedirect(), HTTPSHandler(context=context)).open(request, timeout=12) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError
        data = json.loads(raw)
        mid = data['message']['body']['mid']
        if not isinstance(mid, str) or not mid or len(mid) > 512:
            raise ValueError
        return mid
    except HTTPError as error:
        # Never log Authorization, response bodies, initData or raw exception text.
        logger.warning('MAX API rejected card preparation: HTTP %s', error.code)
        if error.code == 403:
            raise MaxError('Откройте бота, нажмите «Начать», затем вернитесь к визитке и повторите подготовку.',
                           status=409, code='start_bot') from None
        if error.code == 401:
            raise MaxError('Токен бота MAX недействителен. Обратитесь к владельцу сервиса.', status=503, code='bot_auth') from None
        if error.code == 429:
            raise MaxError('MAX ограничил частоту отправки. Повторите через минуту.', status=429, code='max_rate_limit') from None
        raise MaxError(f'MAX отклонил подготовку карточки (HTTP {error.code}). Обратитесь к владельцу сервиса.', code=f'max_http_{error.code}') from None
    except (URLError, OSError) as error:
        raise network_error(error) from None
    except (ValueError, KeyError, TypeError):
        logger.warning('MAX API returned an invalid card preparation response')
        raise MaxError('MAX вернул неполный ответ. Повторите попытку позже.', code='max_response') from None
