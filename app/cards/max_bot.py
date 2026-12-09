"""MAX identity validation and a bounded HTTPS client for user-requested cards."""
import hashlib
import hmac
import json
import ssl
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener, HTTPSHandler

from django.conf import settings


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
        context = ssl.create_default_context(cafile=settings.MAX_API_CA_BUNDLE)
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
        if error.code == 403:
            raise MaxError('Откройте бота, нажмите «Начать», затем вернитесь к визитке и повторите подготовку.',
                           status=409, code='start_bot') from None
        raise MaxError('MAX пока не смог подготовить карточку. Повторите попытку позже.') from None
    except (URLError, OSError, ValueError, KeyError, TypeError):
        raise MaxError('MAX пока не смог подготовить карточку. Повторите попытку позже.') from None
