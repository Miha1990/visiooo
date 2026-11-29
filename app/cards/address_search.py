"""Small, cached proxy for address suggestions; no user-controlled upstream URLs."""
import hashlib
import json
import math
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from config import content_cache


def locations(payload):
    results = []
    for feature in payload.get('features', [])[:5]:
        try:
            lon, lat = feature['geometry']['coordinates'][:2]
            if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (lat, lon)):
                continue
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                continue
            p = feature['properties']
            street = ' '.join(str(p.get(k) or '') for k in ('street', 'housenumber')).strip()
            parts = [p.get('country'), p.get('state'), p.get('city') or p.get('town') or p.get('village'), street, p.get('name')]
            label = ', '.join(dict.fromkeys(str(v) for v in parts if v))[:300]
            if label:
                results.append({'label': label, 'latitude': lat, 'longitude': lon})
        except (KeyError, TypeError, ValueError):
            continue
    return results


@login_required
@require_GET
def search(request):
    query = ' '.join(request.GET.get('q', '').split())
    if not 3 <= len(query) <= 300:
        return JsonResponse({'results': []})
    key = 'address-search:' + hashlib.sha256(query.casefold().encode()).hexdigest()
    cached = content_cache.get(key)
    if cached is not None:
        return JsonResponse({'results': cached})
    throttle = f'address-search-limit:{request.user.pk}'
    cache.add(throttle, 0, 60)
    try:
        count = cache.incr(throttle)
    except ValueError:
        count = 1
    if count > 40:
        return JsonResponse({'error': 'Подождите немного или укажите точку на карте.'}, status=429)
    url = 'https://photon.komoot.io/api/?' + urlencode({'q': query, 'limit': 5, 'lang': 'default'})
    try:
        upstream = Request(url, headers={'User-Agent': 'Visiooo/1.0 (https://visiooo.ru/contacts)', 'Accept': 'application/json'})
        with urlopen(upstream, timeout=5) as response:
            results = locations(json.loads(response.read(262144)))
    except (OSError, ValueError, TypeError, AttributeError):
        return JsonResponse({'error': 'Подсказки сейчас недоступны. Введите адрес и поставьте точку на карте.'}, status=503)
    content_cache.set(key, results, 3600)
    return JsonResponse({'results': results})
