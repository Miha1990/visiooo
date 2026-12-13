"""Cookie identity with an origin/account-bound encrypted recovery credential."""
import base64
import json
import re
from functools import wraps

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.http import JsonResponse
from django.utils.crypto import salted_hmac
from django.views.decorators.csrf import csrf_exempt, csrf_protect


COOKIE = 'visiooo_chat_visitor'
HEADER = 'X-Chat-Recovery'
MAX_AGE = 90 * 86400
SALT = 'cards.chat.visitor-recovery.v1'
MAX_HEADER = 'X-Chat-Max-Init-Data'


def max_visitor_token(request):
    if hasattr(request, '_chat_max_token'):
        return request._chat_max_token
    raw = request.headers.get(MAX_HEADER, '')
    token = None
    if raw:
        from .max_bot import verified_user, MaxError
        if not settings.MAX_BOT_TOKEN or not settings.MAX_BOT_USERNAME:
            raise MaxError('Вход в чат через MAX ещё не настроен.', status=403, code='invalid_session')
        user_id = verified_user(raw)
        token = salted_hmac('card-chat-max-visitor-v1', f'{settings.MAX_BOT_USERNAME}:{user_id}', algorithm='sha256').hexdigest()
    request._chat_max_token = token
    return token


def max_or_csrf(view):
    """Only a freshly verified MAX signature can replace cookie-based CSRF."""
    protected = csrf_protect(view)

    @csrf_exempt
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        from .max_bot import MaxError
        try:
            token = max_visitor_token(request)
        except MaxError as exc:
            return JsonResponse({'error': str(exc)}, status=403)
        return view(request, *args, **kwargs) if token else protected(request, *args, **kwargs)
    return wrapped


def valid_token(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def recovery_cipher(request, workspace):
    scope = json.dumps([str(workspace.pk), request.get_host().lower()], separators=(',', ':'))
    key = salted_hmac(SALT, scope, algorithm='sha256').digest()
    return Fernet(base64.urlsafe_b64encode(key))


def recovered_token(request, workspace, *, max_age=MAX_AGE):
    value = request.headers.get(HEADER, '')
    if not workspace or not value or len(value) > 2048 or not re.fullmatch(r'v1\.[A-Za-z0-9_-]+={0,2}', value):
        return None
    try:
        token = recovery_cipher(request, workspace).decrypt(value[3:].encode(), ttl=max_age).decode('ascii')
    except (InvalidToken, ValueError, TypeError, UnicodeError):
        return None
    return token if valid_token(token) else None


def visitor_identity(request, workspace=None):
    import secrets
    max_token = max_visitor_token(request)
    if max_token:
        return max_token, salted_hmac('card-chat-visitor', max_token, algorithm='sha256').hexdigest()
    token = request.COOKIES.get(COOKIE, '')
    if not valid_token(token):
        token = recovered_token(request, workspace) or secrets.token_hex(32)
    return token, salted_hmac('card-chat-visitor', token, algorithm='sha256').hexdigest()


def recovery_credential(request, workspace, token):
    # Reuse a still-fresh signature to avoid rewriting browser storage on each poll.
    if recovered_token(request, workspace, max_age=MAX_AGE - 86400) == token:
        return request.headers[HEADER]
    return 'v1.' + recovery_cipher(request, workspace).encrypt(token.encode('ascii')).decode('ascii')
