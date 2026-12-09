"""One MAX mini-app for every published card; launch parameters grant no access."""
import json
import logging
import uuid
from urllib.parse import urlsplit

from django.conf import settings
from django.core.cache import cache, caches
from django.core.exceptions import RequestDataTooBig
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from django.utils.crypto import salted_hmac

from .models import Card


def mini_app_response(response):
    # MAX's web client embeds mini-apps. Keep framing limited to MAX and this site.
    response.xframe_options_exempt = True
    response['Content-Security-Policy'] = "frame-ancestors 'self' https://max.ru https://*.max.ru"
    response['X-Robots-Tag'] = 'noindex, nofollow'
    return response


def card_links(card, title='Визитка'):
    if not settings.MAX_BOT_USERNAME:
        return {}
    launch = f'https://max.ru/{settings.MAX_BOT_USERNAME}?startapp=card_{card.pk.hex}'
    preview_link = f'{settings.PUBLIC_BASE_URL}/max/share/{card.pk}'
    title = str(title or 'Визитка')
    rich = bool(settings.MAX_BOT_TOKEN)
    return {'launch': launch, 'preview_link': preview_link,
            'compose': f'https://max.ru/{settings.MAX_BOT_USERNAME}?startapp=share_{card.pk.hex}',
            'rich': rich, 'prepare': f'/max/cards/{card.pk}/share',
            'image': f'{settings.PUBLIC_BASE_URL}/max/cards/{card.pk}/preview.png',
            'title': title}


@never_cache
@require_GET
def entry(request):
    return mini_app_response(render(request, 'cards/max_entry.html'))


@never_cache
@require_GET
def card(request, pk):
    from .views import public
    # Resolve the current address, then use the exact same publication/subscription
    # checks, snapshot, asset routes, HTML cache and analytics as the public website.
    try:
        item = get_object_or_404(Card.objects.only('public_id'), pk=pk, template__isnull=True)
        return mini_app_response(public(request, item.public_id, max_app=True))
    except Http404:
        response = render(request, 'cards/max_entry.html', {'max_unavailable': True}, status=404)
        return mini_app_response(response)


def published_card(pk):
    from .services import public_card
    item = get_object_or_404(Card.objects.only('public_id'), pk=pk, template__isnull=True)
    return public_card(item.public_id)


@never_cache
@require_GET
def share_preview(request, pk):
    """HTML metadata for MAX's crawler and a fixed mini-app handoff for readers."""
    from .views import public_url
    item = published_card(pk)
    if not settings.MAX_BOT_USERNAME:
        from django.shortcuts import redirect
        return redirect(public_url(item))
    content = item.published_revision.content
    links = card_links(item, content.get('name'))
    image = links['image'] + f'?revision={item.published_revision_id}'
    description = ' · '.join(str(content.get(key) or '') for key in ('title', 'company') if content.get(key))
    response = render(request, 'cards/max_share_preview.html', {
        'max_links': links, 'max_browser_url': public_url(item), 'max_preview_image': image,
        'seo': {'title': links['title'], 'description': description or 'Открыть визитку в MAX',
                'url': links['preview_link'] + f'?revision={item.published_revision_id}', 'image': image, 'image_alt': links['title'],
                'indexable': False, 'default_image': False},
    })
    response['X-Robots-Tag'] = 'noindex, nofollow'
    return response


@never_cache
@require_GET
def preview(request, pk):
    from .max_preview import VERSION, artwork
    # Check access even for a cached image and never expose the draft.
    item = published_card(pk)
    key = f'max-artwork:{VERSION}:{settings.APP_BUILD_REVISION}:{item.published_revision_id}'
    store = caches['content']
    data = store.get(key)
    if data is None:
        owner = uuid.uuid4().hex
        lock = 'max-profile-render-lock'
        if not cache.add(lock, owner, 30):
            response = HttpResponse(status=503)
            response['Retry-After'] = '3'
            return response
        try:
            data = artwork(item)
            store.set(key, data, 86400)
        except (RuntimeError, OSError):
            logging.getLogger(__name__).exception('Published profile snapshot failed')
            response = HttpResponse(status=503)
            response['Retry-After'] = '5'
            return response
        finally:
            if cache.get(lock) == owner:
                cache.delete(lock)
    response = HttpResponse(data, content_type='image/png')
    response['X-Robots-Tag'] = 'noindex, nofollow'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@csrf_exempt  # Signed MAX initData replaces cookie authentication; no account mutations.
@never_cache
@require_POST
def prepare_share(request, pk):
    from .max_bot import MaxError, send_card, verified_user
    try:
        if not settings.MAX_BOT_TOKEN or not settings.MAX_BOT_USERNAME:
            raise MaxError('Отправка картинки ещё не подключена. Пока можно отправить ссылку.', status=503)
        if urlsplit(settings.PUBLIC_BASE_URL).scheme != 'https':
            raise MaxError('Для отправки картинки нужен публичный HTTPS-адрес сервиса.', status=503)
        if request.content_type != 'application/json':
            return JsonResponse({'error': 'Ожидается JSON.'}, status=400)
        try:
            if int(request.META.get('CONTENT_LENGTH') or 0) > 32768 or len(request.body) > 32768:
                raise ValueError
            data = json.loads(request.body)
            if not isinstance(data, dict):
                raise ValueError
        except (ValueError, UnicodeError, RequestDataTooBig):
            return JsonResponse({'error': 'Некорректный запрос.'}, status=400)
        user_id = verified_user(data.get('initData'))
        try:
            item = published_card(pk)
        except Http404:
            return JsonResponse({'error': 'Визитка недоступна.'}, status=404)
        identity = salted_hmac('max-share-profile-v4', f'{user_id}:{item.published_revision_id}:{settings.MAX_BOT_USERNAME}:{settings.MAX_BOT_TOKEN}').hexdigest()
        key = 'max-message:' + identity
        mid = cache.get(key)
        if mid:
            return JsonResponse({'mid': mid, 'chatType': 'DIALOG'})
        # A shared per-user guard prevents duplicate concurrent sends and limits
        # preparation across different cards, workers and browser tabs.
        lock = f'max-share-lock:{user_id}'
        if not cache.add(lock, True, 30):
            raise MaxError('Карточка уже готовится. Повторите через несколько секунд.', status=429)
        try:
            limit_key = f'max-share-limit:{user_id}'
            cache.add(limit_key, 0, 60)
            try:
                count = cache.incr(limit_key)
            except ValueError:
                count = 1
            if count > 10:
                raise MaxError('Слишком много попыток. Повторите через минуту.', status=429)
            mid = send_card(user_id, item)
            cache.set(key, mid, 300)
            return JsonResponse({'mid': mid, 'chatType': 'DIALOG'})
        finally:
            cache.touch(lock, 2)
    except MaxError as error:
        response = JsonResponse({'error': str(error), 'code': error.code}, status=error.status)
        if error.status == 429:
            response['Retry-After'] = '30'
        return response
