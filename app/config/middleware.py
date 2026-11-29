import hashlib
from ipaddress import ip_address
from django.conf import settings
from django.core.cache import cache
from django.http import HttpResponse
from django.utils.crypto import salted_hmac
from django.utils.deprecation import MiddlewareMixin
from redis.exceptions import RedisError


def cache_unavailable():
    response = HttpResponse('Сервис временно занят. Повторите запрос через несколько секунд.', status=503)
    response['Retry-After'] = '5'
    response['Cache-Control'] = 'no-store'
    return response


class CacheAvailability(MiddlewareMixin):
    def process_exception(self, request, exception):
        if isinstance(exception, RedisError):
            return cache_unavailable()


class SensitiveRequestLimit:
    """Shared, fail-closed limits; Redis noeviction keeps counters separate from HTML."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == 'POST' and (request.path.startswith('/accounts/') or request.path == '/analytics/consent'):
            remote = request.META.get('REMOTE_ADDR', '')
            if settings.TRUST_PROXY:
                # The loopback-only upstream accepts headers overwritten by our Nginx.
                try:
                    remote = str(ip_address(request.META.get('HTTP_X_REAL_IP', '')))
                except ValueError:
                    pass
            identity = salted_hmac('rate-limit', remote).hexdigest()
            key = 'auth-limit:' + hashlib.sha256((identity + request.path).encode()).hexdigest()
            try:
                cache.add(key, 0, 300)
                try:
                    count = cache.incr(key)
                except ValueError:
                    # The fixed window may have expired between the two commands.
                    count = 1
            except RedisError:
                return cache_unavailable()
            if count > 20:
                response = HttpResponse('Слишком много попыток. Повторите через 5 минут.', status=429)
                response['Retry-After'] = '300'
                return response
        return self.get_response(request)
