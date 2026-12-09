"""Cache anonymous HTML only AFTER a fresh database publication/access check."""
import hashlib
import json
import logging
import time
from django.conf import settings
from django.core.cache import caches
from django.http import HttpResponse
from django.shortcuts import render
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


def render_public(request, card, context):
    revision = getattr(card, 'published_revision_id', None)
    if request.user.is_authenticated or not revision or settings.PUBLIC_CARD_CACHE_TTL <= 0:
        return render(request, 'cards/public.html', context)
    identity = [str(revision), card.public_id, str(card.workspace_id),
                request.build_absolute_uri(request.path), settings.PUBLIC_BASE_URL,
                settings.APP_BUILD_REVISION, card.workspace.chat_available, settings.MAX_BOT_USERNAME,
                bool(context.get('max_app')), bool(settings.MAX_BOT_TOKEN)]
    key = 'public-html:' + hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    cache = caches['content']
    try:
        body = cache.get(key)
        if body is None and not cache.add(key + ':rendering', True, 10):
            # Collapse a cold burst without making availability depend on a lock.
            for _ in range(5):
                time.sleep(.015)
                body = cache.get(key)
                if body is not None:
                    break
        if body is not None:
            return HttpResponse(body)
    except (RedisError, OSError):
        logger.debug('Public HTML cache unavailable; rendering from the database.')
    response = render(request, 'cards/public.html', context)
    try:
        cache.set(key, response.content, timeout=settings.PUBLIC_CARD_CACHE_TTL)
    except (RedisError, OSError):
        pass
    return response
