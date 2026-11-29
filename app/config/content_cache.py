"""Disposable acceleration only. Access decisions and security limits never use this wrapper."""
from django.core.cache import caches
from redis.exceptions import RedisError


def get(key):
    try:
        return caches['content'].get(key)
    except (RedisError, OSError):
        return None


def set(key, value, timeout):
    try:
        return caches['content'].set(key, value, timeout)
    except (RedisError, OSError):
        return False
