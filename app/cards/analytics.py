"""First-party aggregate analytics; no raw IP, full UA, referrer URL or cookies stored."""
from datetime import timedelta, datetime
import logging
import json
import re
from ipaddress import ip_address
from urllib.parse import urlsplit
from django.conf import settings
from django.utils.crypto import salted_hmac
from zoneinfo import ZoneInfo
from contextlib import nullcontext
from django.db import DatabaseError, transaction, connection
from django.db.models import Sum, Count
from django.db.models.functions import TruncDay, TruncWeek, TruncMonth
from django.utils import timezone
from .models import CardDailyViews, CardTrafficDay, CardVisitorDay, SiteTrafficDay, SiteVisitorDay

MOSCOW = ZoneInfo('Europe/Moscow')
logger = logging.getLogger(__name__)
BOT_MARKERS = ('bot', 'crawler', 'spider', 'preview', 'facebookexternalhit', 'vkshare', 'whatsapp')
MONTHS = ('Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь',
          'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь')
DEVICES = {'mobile': 'Телефон', 'tablet': 'Планшет', 'desktop': 'Компьютер', 'unknown': 'Не определено'}
BROWSERS = {'yandex': 'Яндекс Браузер', 'chrome': 'Google Chrome', 'safari': 'Safari',
            'edge': 'Microsoft Edge', 'firefox': 'Mozilla Firefox', 'opera': 'Opera',
            'samsung': 'Samsung Internet', 'other': 'Другой браузер', 'unknown': 'Не определён'}
PLATFORMS = {'iphone': 'iPhone (iOS)', 'ipad': 'iPad (iPadOS)', 'android': 'Android',
             'windows': 'Windows', 'macos': 'macOS', 'linux': 'Linux', 'unknown': 'Не определена'}


def browser_details(agent):
    ua = agent.lower()
    if 'ipad' in ua or ('macintosh' in ua and 'mobile/' in ua):
        device, platform = 'tablet', 'ipad'
    elif 'iphone' in ua or 'ipod' in ua:
        device, platform = 'mobile', 'iphone'
    elif 'android' in ua:
        device, platform = ('mobile' if 'mobile' in ua else 'tablet'), 'android'
    elif 'windows' in ua:
        device, platform = 'desktop', 'windows'
    elif 'macintosh' in ua or 'mac os x' in ua:
        device, platform = 'desktop', 'macos'
    elif 'linux' in ua or 'x11' in ua:
        device, platform = 'desktop', 'linux'
    else:
        device, platform = 'unknown', 'unknown'
    browser = 'other' if ua else 'unknown'
    for name, markers in [('yandex', ('yabrowser/',)), ('edge', ('edg/', 'edgios/', 'edga/')),
                          ('opera', ('opr/', 'opera/', 'opios/')), ('samsung', ('samsungbrowser/',)),
                          ('firefox', ('firefox/', 'fxios/')), ('chrome', ('chrome/', 'crios/')),
                          ('safari', ('safari/',))]:
        if any(marker in ua for marker in markers):
            browser = name
            break
    return device, browser, platform


def hostname(value):
    try:
        parsed = urlsplit(value[:2048])
        host = (parsed.hostname or '').rstrip('.').encode('idna').decode().lower()
        if parsed.scheme not in ('http', 'https') or not host or len(host) > 253:
            return ''
        if not re.fullmatch(r'[a-z0-9.-]+', host) or '..' in host:
            return ''
        return host.removeprefix('www.')
    except (ValueError, UnicodeError):
        return ''


def source_of(request):
    tag = request.GET.get('utm_source', '')
    if re.fullmatch(r'[a-zA-Z0-9_.-]{1,64}', tag):
        return 'utm:' + tag.lower()
    source = hostname(request.META.get('HTTP_REFERER', ''))
    if not source:
        return 'direct'
    return 'internal' if source == hostname(request.build_absolute_uri('/')) else source


def visitor_key(request, card, agent):
    remote = request.META.get('REMOTE_ADDR', '')
    if settings.TRUST_PROXY:
        try:
            remote = str(ip_address(request.META.get('HTTP_X_REAL_IP', '')))
        except ValueError:
            pass
    try:
        remote = str(ip_address(remote))
    except ValueError:
        return None
    value = json.dumps([str(card.workspace_id) if card is not None else 'site', remote, agent[:512]], ensure_ascii=True)
    return salted_hmac('card-visitor-v1' if card is not None else 'site-visitor-v1', value, algorithm='sha256').hexdigest()


def increment_details(request, card, day, agent):
    if request.META.get('HTTP_DNT') == '1' or request.META.get('HTTP_SEC_GPC') == '1':
        return None
    device, browser, platform = browser_details(agent)
    traffic = connection.ops.quote_name(CardTrafficDay._meta.db_table)
    visitors = connection.ops.quote_name(CardVisitorDay._meta.db_table)
    card_id = CardDailyViews._meta.get_field('card').target_field.get_db_prep_value(card.pk, connection)
    key = visitor_key(request, card, agent)
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(f'INSERT INTO {traffic} (card_id, day, source, device, browser, platform, views) '
                           'VALUES (%s, %s, %s, %s, %s, %s, 1) '
                           f'ON CONFLICT (card_id, day, source, device, browser, platform) DO UPDATE SET views = {traffic}.views + 1',
                           [card_id, day, source_of(request), device, browser, platform])
            if key:
                cursor.execute(f'INSERT INTO {visitors} (card_id, day, visitor_key) VALUES (%s, %s, %s) '
                               'ON CONFLICT (card_id, day, visitor_key) DO NOTHING', [card_id, day, key])
                return key if cursor.rowcount == 1 else None


def increment_view(card, day):
    table = connection.ops.quote_name(CardDailyViews._meta.db_table)
    card_id = CardDailyViews._meta.get_field('card').target_field.get_db_prep_value(card.pk, connection)
    # One atomic UPSERT instead of SELECT/get_or_create followed by UPDATE.
    # A savepoint protects callers already inside a transaction (e.g. tests).
    with transaction.atomic() if connection.in_atomic_block else nullcontext():
        with connection.cursor() as cursor:
            cursor.execute(f'INSERT INTO {table} (card_id, day, views) VALUES (%s, %s, 1) '
                           f'ON CONFLICT (card_id, day) DO UPDATE SET views = {table}.views + 1',
                           [card_id, day])


def record_view(request, card):
    if request.method != 'GET' or (request.user.is_authenticated and request.user.pk == card.workspace.owner_id):
        return
    agent = request.META.get('HTTP_USER_AGENT', '')[:512]
    purpose = (request.META.get('HTTP_SEC_PURPOSE', '') + request.META.get('HTTP_PURPOSE', '')).lower()
    if any(marker in agent.lower() for marker in BOT_MARKERS) or 'prefetch' in purpose:
        return
    try:
        day = timezone.localdate(timezone=MOSCOW)
        increment_view(card, day)
        unique_key = increment_details(request, card, day, agent)
        if card.workspace.push_visits or card.workspace.push_unique:
            from workspaces.push import visit_event
            visit_event(card,day,unique_key)
    except DatabaseError:
        # Statistics must not make an otherwise available public card fail.
        logger.warning('Не удалось полностью обновить статистику визитки.')


def month_shift(day, offset):
    number = day.year * 12 + day.month - 1 + offset
    return day.replace(year=number // 12, month=number % 12 + 1, day=1)


def report(cards, period='day', today=None, *, site=False):
    today = today or timezone.localdate(timezone=MOSCOW)
    period = period if period in ('day', 'week', 'month') else 'day'
    if period == 'month':
        start = month_shift(today, -11)
        keys = [month_shift(start, index) for index in range(12)]
        bucket = lambda day: day.replace(day=1)
    elif period == 'week':
        monday = today - timedelta(days=today.weekday())
        start = monday - timedelta(weeks=11)
        keys = [start + timedelta(weeks=index) for index in range(12)]
        bucket = lambda day: day - timedelta(days=day.weekday())
    else:
        start = today - timedelta(days=29)
        keys = [start + timedelta(days=index) for index in range(30)]
        bucket = lambda day: day
    counters = dict.fromkeys(keys, 0)
    daily_records = SiteTrafficDay.objects.all() if site else CardDailyViews.objects.filter(card__in=cards)
    daily = daily_records.filter(day__gte=start, day__lte=today).values('day').annotate(total=Sum('views'))
    for item in daily:
        counters[bucket(item['day'])] += item['total']
    maximum = max(counters.values(), default=0)
    rows = []
    for day, count in counters.items():
        if period == 'month':
            label = f'{MONTHS[day.month - 1]} {day.year}'
        elif period == 'week':
            end = min(day + timedelta(days=6), today)
            label = f'{day:%d.%m.%Y} — {end:%d.%m.%Y}'
        else:
            label = f'{day:%d.%m.%Y}'
        rows.append({'label': label, 'views': count, 'percent': max(2, round(count * 100 / maximum)) if count else 0})
    visitor_records = SiteVisitorDay.objects.all() if site else CardVisitorDay.objects.filter(card__in=cards)
    visitors = visitor_records.filter(day__gte=start, day__lte=today)
    trunc = {'day': TruncDay, 'week': TruncWeek, 'month': TruncMonth}[period]
    unique_buckets = {item['bucket'].date() if isinstance(item['bucket'], datetime) else item['bucket']: item['total']
                      for item in visitors.annotate(bucket=trunc('day')).values('bucket').annotate(total=Count('visitor_key', distinct=True))}
    for row, day in zip(rows, keys):
        row['unique_visitors'] = unique_buckets.get(day, 0)
    traffic_records = SiteTrafficDay.objects.all() if site else CardTrafficDay.objects.filter(card__in=cards)
    traffic = traffic_records.filter(day__gte=start, day__lte=today)
    classified = traffic.aggregate(total=Sum('views'))['total'] or 0
    breakdowns = []
    for field, title, labels in [('source', 'Источники переходов', {'direct': 'Прямой переход или источник скрыт', 'internal': 'Внутренний переход'}),
                                 ('device', 'Устройства', DEVICES), ('browser', 'Браузеры', BROWSERS),
                                 ('platform', 'Операционные системы', PLATFORMS)]:
        data = list(traffic.values(field).annotate(views=Sum('views')).order_by('-views', field)[:20])
        items = [{'label': labels.get(item[field], ('UTM: ' + item[field][4:]) if item[field].startswith('utm:') else item[field]),
                  'views': item['views'], 'percent': round(item['views'] * 100 / classified, 1) if classified else 0} for item in data]
        remainder = classified - sum(item['views'] for item in items)
        if remainder:
            items.append({'label': 'Остальные', 'views': remainder, 'percent': round(remainder * 100 / classified, 1)})
        breakdowns.append({'title': title, 'items': items})
    return {'period': period, 'rows': rows, 'total_views': sum(counters.values()), 'start': start, 'end': today,
            'unique_visitors': visitors.aggregate(total=Count('visitor_key', distinct=True))['total'],
            'classified_views': classified, 'breakdowns': breakdowns,
            'period_title': {'day': 'Последние 30 дней', 'week': 'Последние 12 недель', 'month': 'Последние 12 месяцев'}[period]}
