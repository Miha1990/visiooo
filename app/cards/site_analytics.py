"""Aggregate public website traffic separately from customer card views."""
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, connection, transaction
from django.template.response import TemplateResponse
from django.utils import timezone
from django.views.decorators.http import require_GET
from . import analytics
from .models import SiteTrafficDay, SiteVisitorDay


PUBLIC_PAGES = frozenset(('home', 'pricing', 'contacts', 'example', 'legal_document'))


def record(request):
    if request.user.is_authenticated and request.user.is_staff:
        return
    if request.META.get('HTTP_DNT') == '1' or request.META.get('HTTP_SEC_GPC') == '1':
        return
    agent = request.META.get('HTTP_USER_AGENT', '')[:512]
    purpose = (request.META.get('HTTP_SEC_PURPOSE', '') + request.META.get('HTTP_PURPOSE', '')).lower()
    if any(marker in agent.lower() for marker in analytics.BOT_MARKERS) or 'prefetch' in purpose:
        return
    day = timezone.localdate(timezone=analytics.MOSCOW)
    device, browser, platform = analytics.browser_details(agent)
    key = analytics.visitor_key(request, None, agent)
    traffic = connection.ops.quote_name(SiteTrafficDay._meta.db_table)
    visitors = connection.ops.quote_name(SiteVisitorDay._meta.db_table)
    try:
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(f'INSERT INTO {traffic} (day, source, device, browser, platform, views) '
                               'VALUES (%s, %s, %s, %s, %s, 1) '
                               f'ON CONFLICT (day, source, device, browser, platform) DO UPDATE SET views = {traffic}.views + 1',
                               [day, analytics.source_of(request), device, browser, platform])
                if key:
                    cursor.execute(f'INSERT INTO {visitors} (day, visitor_key) VALUES (%s, %s) '
                                   'ON CONFLICT (day, visitor_key) DO NOTHING', [day, key])
    except DatabaseError:
        analytics.logger.warning('Не удалось обновить статистику сайта.')


class SiteAnalyticsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        match = request.resolver_match
        if (request.method == 'GET' and response.status_code == 200 and match
                and match.url_name in PUBLIC_PAGES
                and response.get('Content-Type', '').split(';')[0] == 'text/html'):
            record(request)
        return response


@require_GET
def dashboard(request):
    if not request.user.has_perm('cards.view_sitetrafficday'):
        raise PermissionDenied
    context = {**admin.site.each_context(request),
               **analytics.report(None, request.GET.get('period', 'day'), site=True),
               'title': 'Аналитика сайта'}
    return TemplateResponse(request, 'admin/site_analytics.html', context)
