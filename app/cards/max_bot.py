"""MAX identity validation and a bounded HTTPS client for user-requested cards."""
import hashlib
import hmac
from html import escape
import json
import logging
from pathlib import Path
import re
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


def api_error_code(error):
    """Keep only a short machine code; never expose upstream messages or bodies."""
    try:
        raw = error.read(8193)
        if len(raw) > 8192:
            return 'unknown'
        data = json.loads(raw)
        code = data.get('code') if isinstance(data, dict) else None
        if not isinstance(code, str) or not re.fullmatch(r'[a-z][a-z0-9_.-]{0,79}', code):
            return 'unknown'
        if settings.MAX_BOT_TOKEN and settings.MAX_BOT_TOKEN in code:
            return 'unknown'
        return code
    except (OSError, ValueError, TypeError, AttributeError):
        return 'unknown'


def response_error(error):
    code = api_error_code(error)
    logger.warning('MAX API rejected card preparation: HTTP %s, code=%s', error.code, code)
    # A missing personal dialog can be reported as 404, as well as a denied
    # dialog as 403. Do not equate every 404 (e.g. a missing app) with this case.
    if error.code == 403 or (error.code == 404 and code in {
            'chat.not.found', 'user.not.found', 'recipient.not.found', 'chat.denied'}):
        return MaxError('Откройте чат с ботом, нажмите «Начать», затем вернитесь к визитке и повторите подготовку.',
                        status=409, code='start_bot')
    if error.code == 401:
        return MaxError('Токен бота MAX недействителен. Обратитесь к владельцу сервиса.', status=503, code='bot_auth')
    if error.code == 429:
        return MaxError('MAX ограничил частоту отправки. Повторите через минуту.', status=429, code='max_rate_limit')
    if code == 'attachment.not.ready':
        return MaxError('MAX ещё обрабатывает картинку. Повторите подготовку через несколько секунд.', code='max_image_pending')
    detail = f', {code}' if code != 'unknown' else ''
    return MaxError(f'MAX отклонил подготовку карточки (HTTP {error.code}{detail}). Обратитесь к владельцу сервиса.',
                    code=f'max_http_{error.code}')


def send_card(user_id, card):
    """Prepare in the authenticated user's bot dialog, never in an arbitrary chat."""
    content = card.published_revision.content
    launch = f'https://max.ru/{settings.MAX_BOT_USERNAME}?startapp=card_{card.pk.hex}'
    name = escape(str(content.get('name') or 'Визитка'))
    # MAX removes bot keyboards during forwarding. Put the action in the caption
    # as a named HTML link, and use an actual image rather than a transient preview.
    payload = {'text': f'<b>{name}</b>\n\n<a href="{escape(launch, quote=True)}">Открыть визитку</a>',
               'format': 'html', 'notify': False,
               'attachments': [
                   {'type': 'image', 'payload': {'url': f'{settings.PUBLIC_BASE_URL}/max/cards/{card.pk}/preview.png?revision={card.published_revision_id}&format=profile-v3'}},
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
        body = data['message']['body']
        mid = body['mid']
        if not isinstance(mid, str) or not mid or len(mid) > 512:
            raise ValueError
        # A successful HTTP status alone does not prove that the share is usable.
        # Do not let the user forward another name-only message if MAX drops data.
        attachments = body.get('attachments')
        markup = body.get('markup')
        has_image = isinstance(attachments, list) and any(
            isinstance(item, dict) and item.get('type') == 'image' and isinstance(item.get('payload'), dict)
            and any(item['payload'].get(key) for key in ('token', 'photo_id', 'url')) for item in attachments)
        has_link = isinstance(markup, list) and any(isinstance(item, dict) and item.get('type') == 'link' and item.get('url') == launch for item in markup)
        if not has_image or not has_link:
            logger.warning('MAX card preparation incomplete: image=%s, caption_link=%s', has_image, has_link)
            raise MaxError('MAX не подтвердил фото и ссылку в карточке. Отправка остановлена; повторите подготовку позже.',
                           code='max_card_incomplete')
        return mid
    except HTTPError as error:
        # Never log Authorization, response bodies, initData or raw exception text.
        raise response_error(error) from None
    except (URLError, OSError) as error:
        raise network_error(error) from None
    except (ValueError, KeyError, TypeError):
        logger.warning('MAX API returned an invalid card preparation response')
        raise MaxError('MAX вернул неполный ответ. Повторите попытку позже.', code='max_response') from None
