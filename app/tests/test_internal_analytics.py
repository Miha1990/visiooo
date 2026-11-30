from datetime import date, timedelta
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
from django.core.management import call_command
from django.db import DatabaseError
from django.test import Client, RequestFactory, SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from cards.analytics import browser_details, report, source_of, visitor_key, MOSCOW
from cards.models import CardDailyViews, CardTrafficDay, CardVisitorDay
from cards.services import create_card, publish_card
from tests import test_visual_editor as fixtures

ANDROID = 'Mozilla/5.0 (Linux; Android 13) Chrome/130.0 Mobile Safari/537.36'
IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Mobile/15E148 Safari/604.1'
YANDEX = 'Mozilla/5.0 (Windows NT 10.0) Chrome/130.0 YaBrowser/24.10 Safari/537.36'


class TrafficClassificationTests(SimpleTestCase):
    def test_browser_precedence_and_device_platform_detection(self):
        for agent, expected in [
            (ANDROID, ('mobile','chrome','android')), (IPHONE, ('mobile','safari','iphone')),
            (YANDEX, ('desktop','yandex','windows')),
            ('Mozilla/5.0 (iPhone) CriOS/130.0 Mobile/15 Safari/604.1', ('mobile','chrome','iphone')),
            ('Mozilla/5.0 (iPad) Version/18.0 Mobile/15 Safari/604.1', ('tablet','safari','ipad')),
            ('Mozilla/5.0 (Macintosh; Intel Mac OS X) Version/18.0 Mobile/15 Safari/604.1', ('tablet','safari','ipad')),
            ('Mozilla/5.0 (Linux; Android 13) Chrome/130 Safari/537.36', ('tablet','chrome','android')),
            ('Mozilla/5.0 (Windows NT 10.0) Chrome/130 Safari/537 Edg/130', ('desktop','edge','windows')),
            ('Mozilla/5.0 (Linux; Android) Chrome/130 Mobile Safari/537 SamsungBrowser/25', ('mobile','samsung','android')),
            ('Mozilla/5.0 (Windows NT 10.0) Chrome/130 OPR/110 Safari/537', ('desktop','opera','windows')),
            ('Mozilla/5.0 (X11; Linux x86_64) Firefox/130', ('desktop','firefox','linux')),
            ('Mozilla/5.0 (Macintosh) Version/18.0 Safari/605', ('desktop','safari','macos')),
            ('', ('unknown','unknown','unknown')),
        ]:
            with self.subTest(agent=agent):
                self.assertEqual(browser_details(agent), expected)

    @override_settings(ALLOWED_HOSTS=['testserver'])
    def test_sources_keep_only_domain_or_safe_explicit_tag(self):
        factory = RequestFactory()
        for ref, query, expected in [
            ('https://www.google.com/search?q=private#secret', '', 'google.com'),
            ('https://t.me/private/chat?token=secret', '', 't.me'),
            ('https://testserver/c/another', '', 'internal'),
            ('', '?utm_source=Telegram', 'utm:telegram'),
            ('https://vk.com/private', '?utm_source=telegram', 'utm:telegram'),
            ('https://vk.com/private', '?utm_source=private@example.com', 'vk.com'),
            ('javascript:alert(1)', '', 'direct'), ('http://[broken', '', 'direct'),
            ('https://bad..host/path', '', 'direct'), ('', '', 'direct'),
        ]:
            with self.subTest(ref=ref, query=query):
                request=factory.get('/c/test'+query, HTTP_REFERER=ref)
                self.assertEqual(source_of(request), expected)

    def test_visitor_codes_are_workspace_scoped_and_ignore_untrusted_forwarded_headers(self):
        factory=RequestFactory();card=SimpleNamespace(workspace_id='one')
        request=factory.get('/', REMOTE_ADDR='203.0.113.1',HTTP_X_REAL_IP='198.51.100.10',HTTP_X_FORWARDED_FOR='1.2.3.4')
        other=factory.get('/', REMOTE_ADDR='203.0.113.1')
        with override_settings(TRUST_PROXY=False):
            key=visitor_key(request,card,IPHONE)
            self.assertEqual(key,visitor_key(other,card,IPHONE))
            self.assertNotEqual(key,visitor_key(request,SimpleNamespace(workspace_id='two'),IPHONE))
        with override_settings(TRUST_PROXY=True):
            self.assertNotEqual(key,visitor_key(request,card,IPHONE))
            request.META['HTTP_X_REAL_IP']='invalid'
            self.assertEqual(key,visitor_key(request,card,IPHONE))
        self.assertIsNone(visitor_key(factory.get('/',REMOTE_ADDR='invalid'),card,IPHONE))


class InternalAnalyticsTests(TestCase):
    def setUp(self):
        fixtures.VisualEditorTests.setUp(self)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        self.card.refresh_from_db()
        self.public=f'/c/{self.card.public_id}'
        self.visitor=Client()

    def open(self, **headers):
        return self.visitor.get(self.public, HTTP_USER_AGENT=IPHONE, **headers)

    def test_repeated_cached_openings_count_views_once_per_unique_visitor(self):
        self.open(HTTP_REFERER='https://www.google.com/search?q=secret')
        self.open(HTTP_REFERER='https://vk.com/private?token=secret')
        self.assertEqual(CardDailyViews.objects.get().views,2)
        self.assertEqual(CardVisitorDay.objects.count(),1)
        self.assertEqual(set(CardTrafficDay.objects.values_list('source',flat=True)),{'google.com','vk.com'})
        self.assertEqual(set(CardTrafficDay.objects.values_list('browser','platform','device')),{('safari','iphone','mobile')})
        self.assertEqual(len(CardVisitorDay.objects.get().visitor_key),64)
        response=self.client.get('/app/analytics')
        self.assertEqual(response.context['unique_visitors'],1)
        self.assertContains(response,'Источники переходов');self.assertContains(response,'iPhone (iOS)')
        self.assertNotContains(response,'q=secret');self.assertNotContains(response,'token=secret')
        self.assertNotIn('visiooo_analytics', self.open().cookies)

    @override_settings(TRUST_PROXY=True)
    def test_different_forwarded_visitors_and_dnt_are_handled(self):
        for ip in ['198.51.100.1','198.51.100.2']:
            self.open(HTTP_X_REAL_IP=ip)
        for optout in [{'HTTP_DNT':'1'}, {'HTTP_SEC_GPC':'1'}]:
            self.open(**optout)
        self.assertEqual(CardDailyViews.objects.get().views,4)
        self.assertEqual(CardVisitorDay.objects.count(),2)
        self.assertEqual(sum(CardTrafficDay.objects.values_list('views',flat=True)),2)
        self.assertEqual(self.client.get('/app/analytics').context['classified_views'],2)

    def test_all_cards_deduplicate_visitors_and_filter_counts(self):
        second=create_card(self.user)
        publish_card(self.user,second.pk,second.draft_version)
        self.open()
        self.visitor.get(f'/c/{second.public_id}', HTTP_USER_AGENT=IPHONE)
        self.assertEqual(CardVisitorDay.objects.count(),2)
        self.assertEqual(report([self.card,second])['unique_visitors'],1)
        selected=self.client.get('/app/analytics',{'card':self.card.pk})
        self.assertEqual(selected.context['total_views'],1)
        self.assertEqual(selected.context['unique_visitors'],1)

    def test_uniques_are_distinct_over_week_month_and_year_boundaries(self):
        for day, key in [(date(2026,12,31),'a'*64),(date(2027,1,1),'a'*64),(date(2027,1,2),'b'*64),
                         (date(2027,1,3),'c'*64)]:
            CardVisitorDay.objects.create(card=self.card,day=day,visitor_key=key)
        for period in ['day','week','month']:
            result=report([self.card],period,date(2027,1,2))
            self.assertEqual(result['unique_visitors'],2)
        self.assertEqual(report([self.card],'week',date(2027,1,2))['rows'][-1]['unique_visitors'],2)
        months=report([self.card],'month',date(2027,1,2))
        self.assertEqual(months['rows'][-2]['unique_visitors'],1)
        self.assertEqual(months['rows'][-1]['unique_visitors'],2)

    def test_details_failure_does_not_break_published_page_or_general_counter(self):
        with patch('cards.analytics.increment_details',side_effect=DatabaseError),self.assertLogs('cards.analytics',level='WARNING'):
            self.assertEqual(self.open().status_code,200)
        self.assertEqual(CardDailyViews.objects.get().views,1)

    def test_bots_owner_and_prefetch_create_no_detailed_records(self):
        self.visitor.get(self.public,HTTP_USER_AGENT='Googlebot')
        self.open(HTTP_PURPOSE='prefetch')
        self.client.get(self.public)
        self.assertFalse(CardVisitorDay.objects.exists());self.assertFalse(CardTrafficDay.objects.exists())

    def test_legacy_views_do_not_invent_details_and_cleanup_preserves_general_totals(self):
        today=timezone.localdate(timezone=MOSCOW)
        CardDailyViews.objects.create(card=self.card,day=today,views=100)
        response=self.client.get('/app/analytics')
        self.assertEqual(response.context['classified_views'],0)
        self.assertEqual(response.context['unique_visitors'],0)
        self.open()
        old=today-timedelta(days=401)
        CardVisitorDay.objects.create(card=self.card,day=old,visitor_key='a'*64)
        CardTrafficDay.objects.create(card=self.card,day=old,source='direct',device='mobile',browser='safari',platform='iphone',views=10)
        call_command('cleanup_card_analytics',stdout=StringIO())
        self.assertFalse(CardVisitorDay.objects.filter(day=old).exists())
        self.assertFalse(CardTrafficDay.objects.filter(day=old).exists())
        self.assertEqual(CardDailyViews.objects.get().views,101)
        self.assertEqual(CardVisitorDay.objects.count(),1)

    def test_old_external_counter_endpoint_and_frontend_are_removed(self):
        self.assertEqual(self.visitor.get('/analytics/consent').status_code,404)
        for path in ['/','/pricing','/contacts','/legal/privacy','/legal/cookies','/legal/analytics',self.public]:
            response=self.visitor.get(path)
            self.assertEqual(response.status_code,200)
            self.assertNotContains(response,'analytics-config')
            self.assertNotContains(response,'analytics-consent.js')
            self.assertNotContains(response,'data-analytics-banner')

    def test_foreign_traffic_and_unique_codes_are_not_in_owner_report(self):
        from accounts.models import User
        from workspaces.models import Workspace, Membership
        user=User.objects.create_user('foreign-stats@example.test')
        space=Workspace.objects.create(owner=user);Membership.objects.create(workspace=space,user=user)
        foreign=create_card(user)
        today=timezone.localdate(timezone=MOSCOW)
        CardTrafficDay.objects.create(card=foreign,day=today,source='foreign-private.example',device='mobile',browser='safari',platform='iphone',views=900)
        CardVisitorDay.objects.create(card=foreign,day=today,visitor_key='f'*64)
        response=self.client.get('/app/analytics')
        self.assertEqual(response.context['classified_views'],0)
        self.assertEqual(response.context['unique_visitors'],0)
        self.assertNotContains(response,'foreign-private.example')
        self.assertEqual(self.client.get('/app/analytics',{'card':foreign.pk}).status_code,404)

    def test_source_percentages_use_detailed_views_and_keep_other_sources(self):
        today=timezone.localdate(timezone=MOSCOW)
        CardDailyViews.objects.create(card=self.card,day=today,views=1000)
        for index in range(21):
            CardTrafficDay.objects.create(card=self.card,day=today,source=f'source-{index}.example',device='mobile',browser='safari',platform='iphone',views=1)
        result=report([self.card])
        self.assertEqual(result['classified_views'],21)
        sources=result['breakdowns'][0]['items']
        self.assertEqual(len(sources),21)
        self.assertEqual(sources[-1]['label'],'Остальные')
        self.assertEqual(sum(item['views'] for item in sources),21)
        self.assertEqual(sources[0]['percent'],4.8)
