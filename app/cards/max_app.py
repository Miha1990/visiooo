"""One MAX mini-app for every published card; launch parameters grant no access."""
from urllib.parse import urlencode

from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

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
    title = str(title or 'Визитка')
    return {'launch': launch, 'share': 'https://max.ru/:share?' + urlencode({'text': title + '\n' + launch}),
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
