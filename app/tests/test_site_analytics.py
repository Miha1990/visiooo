from datetime import date, timedelta
from io import StringIO
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db import DatabaseError
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone
from cards.analytics import MOSCOW, report, visitor_key
from cards.models import SiteTrafficDay, SiteVisitorDay
from tests.test_internal_analytics import IPHONE, YANDEX


@override_settings(ALLOWED_HOSTS=['testserver'], TRUST_PROXY=False)
class SiteAnalyticsTests(TestCase):
    def open(self, path='/', **headers):
        return self.client.get(path, HTTP_USER_AGENT=IPHONE, **headers)

    def staff(self, allowed=False):
        user = get_user_model().objects.create_user(email='admin@example.test', password='password', is_staff=True)
        if allowed:
            user.user_permissions.add(Permission.objects.get(codename='view_sitetrafficday'))
        self.client.force_login(user)
        return user

    def test_sources_and_devices_are_aggregated_and_visitors_deduplicate_across_pages(self):
        self.assertEqual(self.open(HTTP_REFERER='https://www.google.com/search?q=private').status_code, 200)
        self.assertEqual(self.open('/pricing?utm_source=Telegram').status_code, 200)
        self.assertEqual(self.open('/contacts', HTTP_REFERER='http://testserver/pricing').status_code, 200)
        self.assertEqual(sum(SiteTrafficDay.objects.values_list('views', flat=True)), 3)
        self.assertEqual(set(SiteTrafficDay.objects.values_list('source', flat=True)), {'google.com', 'utm:telegram', 'internal'})
        self.assertEqual(set(SiteTrafficDay.objects.values_list('device', 'browser', 'platform')), {('mobile', 'safari', 'iphone')})
        self.assertEqual(SiteVisitorDay.objects.count(), 1)
        stored = str(list(SiteTrafficDay.objects.values())) + str(list(SiteVisitorDay.objects.values()))
        for secret in ('q=private', IPHONE, '127.0.0.1'):
            self.assertNotIn(secret, stored)
        self.assertEqual(len(SiteVisitorDay.objects.get().visitor_key), 64)
        stats = report(None, site=True)
        self.assertEqual((stats['total_views'], stats['unique_visitors']), (3, 1))
        self.assertEqual(stats['rows'][-1]['unique_visitors'], 1)

    @override_settings(TRUST_PROXY=True)
    def test_repeated_views_increment_and_different_visitors_are_counted(self):
        for ip in ('198.51.100.1', '198.51.100.1', '198.51.100.2'):
            self.open(HTTP_X_REAL_IP=ip)
        self.assertEqual(SiteTrafficDay.objects.get().views, 3)
        self.assertEqual(SiteVisitorDay.objects.count(), 2)

    def test_bots_prefetch_optouts_and_non_public_pages_do_not_count(self):
        for headers in ({'HTTP_DNT':'1'}, {'HTTP_SEC_GPC':'1'}, {'HTTP_PURPOSE':'prefetch'}, {'HTTP_SEC_PURPOSE':'prefetch'}):
            self.open(**headers)
        self.client.get('/', HTTP_USER_AGENT='Googlebot')
        self.client.head('/')
        self.client.post('/')
        for path in ('/health/live', '/robots.txt', '/app/cards', '/admin/', '/accounts/login', '/missing-page', '/examples/missing'):
            self.open(path)
        self.assertFalse(SiteTrafficDay.objects.exists())
        self.assertFalse(SiteVisitorDay.objects.exists())
        self.staff()
        self.open()
        self.assertFalse(SiteTrafficDay.objects.exists())

    def test_database_failure_does_not_break_public_page(self):
        with patch('cards.site_analytics.connection.cursor', side_effect=DatabaseError('unavailable')):
            with self.assertLogs('cards.analytics', level='WARNING'):
                self.assertEqual(self.open().status_code, 200)
        self.assertFalse(SiteTrafficDay.objects.exists())

    def test_admin_requires_staff_and_explicit_permission(self):
        self.assertEqual(self.client.get('/admin/analytics/').status_code, 302)
        self.staff()
        self.assertEqual(self.client.get('/admin/analytics/').status_code, 403)
        self.assertNotContains(self.client.get('/admin/'), 'href="/admin/analytics/"')
        self.client.logout()
        user = get_user_model().objects.create_user(email='customer@example.test', password='password')
        user.user_permissions.add(Permission.objects.get(codename='view_sitetrafficday'))
        self.client.force_login(user)
        self.assertEqual(self.client.get('/admin/analytics/').status_code, 302)

    def test_admin_report_navigation_and_period_filters(self):
        self.open('/?utm_source=vk')
        self.staff(allowed=True)
        self.assertContains(self.client.get('/admin/'), 'Аналитика сайта')
        for period, rows in [('day', 30), ('week', 12), ('month', 12), ('invalid', 30)]:
            response = self.client.get('/admin/analytics/', {'period': period})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.context['total_views'], 1)
            self.assertEqual(len(response.context['rows']), rows)
            self.assertContains(response, 'UTM: vk')
            self.assertContains(response, 'Safari')
            self.assertContains(response, 'iPhone (iOS)')
            self.assertIn('no-store', response['Cache-Control'])
        self.assertRedirects(self.client.get('/admin/cards/sitetrafficday/'), '/admin/analytics/', fetch_redirect_response=False)
        self.assertEqual(self.client.post('/admin/analytics/').status_code, 405)

    def test_site_report_dates_deduplication_and_card_isolation(self):
        for day, views in [(date(2025,12,31),2), (date(2026,1,1),3), (date(2026,1,2),10)]:
            SiteTrafficDay.objects.create(day=day, source='vk.com', device='desktop', browser='yandex', platform='windows', views=views)
            SiteVisitorDay.objects.create(day=day, visitor_key='same-visitor')
        stats = report(None, 'week', date(2026,1,1), site=True)
        self.assertEqual(stats['total_views'], 5)
        self.assertEqual(stats['unique_visitors'], 1)
        self.assertEqual(stats['rows'][-1]['views'], 5)
        self.assertEqual(stats['rows'][-1]['unique_visitors'], 1)
        self.assertEqual(report([], today=date(2026,1,1))['total_views'], 0)

    def test_site_codes_are_separate_from_workspace_visitor_codes(self):
        from types import SimpleNamespace
        request = RequestFactory().get('/', REMOTE_ADDR='198.51.100.1')
        self.assertNotEqual(visitor_key(request, None, YANDEX), visitor_key(request, SimpleNamespace(workspace_id='site'), YANDEX))

    def test_cleanup_removes_old_site_records(self):
        today = timezone.localdate(timezone=MOSCOW)
        for age in (400, 401):
            day = today-timedelta(days=age)
            SiteTrafficDay.objects.create(day=day, source='direct', device='unknown', browser='unknown', platform='unknown', views=1)
            SiteVisitorDay.objects.create(day=day, visitor_key='visitor')
        call_command('cleanup_card_analytics', stdout=StringIO())
        self.assertEqual(SiteTrafficDay.objects.count(), 1)
        self.assertEqual(SiteVisitorDay.objects.count(), 1)
