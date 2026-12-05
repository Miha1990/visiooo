from datetime import timedelta
from pathlib import Path
import os
import runpy
from unittest.mock import patch
from django.core.cache import caches
from django.core.management import call_command, CommandError
from django.db import connection
from django.test import Client, TestCase, SimpleTestCase, override_settings, RequestFactory
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from redis.exceptions import ConnectionError as RedisConnectionError
from billing.models import Subscription, AccessGrant
from cards.models import Card, CardDailyViews
from cards.services import public_card, publish_card, save_card
from config.middleware import SensitiveRequestLimit
from tests import test_visual_editor as fixtures


class PublicCapacityTests(TestCase):
    def setUp(self):
        fixtures.VisualEditorTests.setUp(self)
        for alias in ('default', 'content'):
            caches[alias].clear()
        publish_card(self.user, self.card.pk, self.card.draft_version)
        self.card.refresh_from_db()
        self.public = f'/c/{self.card.public_id}'
        self.visitor = Client()

    def test_warm_page_uses_one_select_and_counts_every_view(self):
        first = self.visitor.get(self.public)
        with CaptureQueriesContext(connection) as queries, patch('cards.public_cache.render', side_effect=AssertionError('warm hit must reuse HTML')):
            second = self.visitor.get(self.public)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.content, second.content)
        selects = [q['sql'] for q in queries if q['sql'].lstrip().upper().startswith('SELECT')]
        self.assertEqual(len(selects), 1, selects)
        self.assertNotIn('"draft"', selects[0]);self.assertNotIn('"content"', selects[0])
        self.assertEqual(CardDailyViews.objects.get(card=self.card).views, 2)
        self.assertIn('no-store', second['Cache-Control'])

    def test_owner_navigation_and_drafts_never_leak_into_shared_cache(self):
        owner = self.client.get(self.public)
        self.assertContains(owner, 'owner-preview-nav')
        self.assertNotContains(self.visitor.get(self.public), 'owner-preview-nav')
        save_card(self.user, self.card.pk, self.card.draft_version, {**self.card.draft, 'name':'SECRET UNPUBLISHED DRAFT'})
        self.assertNotContains(self.visitor.get(self.public), 'SECRET UNPUBLISHED DRAFT')

    def test_publish_changes_cache_key_immediately(self):
        self.visitor.get(self.public)
        save_card(self.user, self.card.pk, self.card.draft_version, {**self.card.draft, 'name':'New published revision'})
        self.card.refresh_from_db();publish_card(self.user, self.card.pk, self.card.draft_version)
        self.assertContains(self.visitor.get(self.public), 'New published revision')

    def test_cached_html_cannot_bypass_unpublish_block_or_deleted_status(self):
        self.visitor.get(self.public)
        for changes in ({'status':'draft'}, {'blocked':True}, {'status':'deleted'}):
            Card.objects.filter(pk=self.card.pk).update(**changes)
            self.assertEqual(self.visitor.get(self.public).status_code, 404)
            Card.objects.filter(pk=self.card.pk).update(status='published', blocked=False)

    def test_cached_html_cannot_bypass_subscription_expiry_or_owner_deactivation(self):
        self.visitor.get(self.public)
        Subscription.objects.filter(pk=self.sub.pk).update(paid_until=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.visitor.get(self.public).status_code, 404)
        Subscription.objects.filter(pk=self.sub.pk).update(paid_until=timezone.now()+timedelta(days=1))
        self.user.is_active=False;self.user.save(update_fields=['is_active'])
        self.assertEqual(self.visitor.get(self.public).status_code, 404)

    def test_grants_are_checked_in_same_query_and_revocation_is_immediate(self):
        Subscription.objects.filter(pk=self.sub.pk).update(status='expired')
        grant=AccessGrant.objects.create(user=self.user,workspace=self.space,permanent=True)
        with self.assertNumQueries(1):
            self.assertEqual(public_card(self.card.public_id).pk,self.card.pk)
        self.assertEqual(self.visitor.get(self.public).status_code,200)
        grant.revoked_at=timezone.now();grant.save(update_fields=['revoked_at'])
        self.assertEqual(self.visitor.get(self.public).status_code,404)

    def test_host_and_deployment_are_part_of_html_cache_key(self):
        first=self.visitor.get(self.public,HTTP_HOST='testserver')
        with override_settings(ALLOWED_HOSTS=['testserver','localhost']), patch('cards.public_cache.render', wraps=__import__('django.shortcuts',fromlist=['render']).render) as renderer:
            second=self.visitor.get(self.public,HTTP_HOST='localhost')
            self.assertEqual(renderer.call_count,1)
        self.assertEqual(first.status_code,200);self.assertEqual(second.status_code,200)
        with override_settings(APP_BUILD_REVISION='new-release'),patch('cards.public_cache.render', wraps=__import__('django.shortcuts',fromlist=['render']).render) as renderer:
            self.visitor.get(self.public);self.assertEqual(renderer.call_count,1)

    def test_content_cache_outage_falls_back_to_rendering(self):
        with patch.object(caches['content'],'get',side_effect=RedisConnectionError('offline')):
            self.assertEqual(self.visitor.get(self.public).status_code,200)

    def test_qr_is_cached_but_publication_gate_still_applies(self):
        path=self.public+'/qr.png';self.assertEqual(self.visitor.get(path).status_code,200)
        with patch('cards.views.qrcode.make',side_effect=AssertionError('reuse PNG')):
            self.assertEqual(self.visitor.get(path).status_code,200)
        Card.objects.filter(pk=self.card.pk).update(status='draft')
        self.assertEqual(self.visitor.get(path).status_code,404)

    def test_ready_checks_cache_and_does_not_expose_details(self):
        with patch.object(caches['default'],'set',side_effect=RedisConnectionError('secret redis address')):
            response=self.visitor.get('/health/ready')
        self.assertEqual(response.status_code,503)
        self.assertNotIn(b'secret',response.content)

    @override_settings(APP_BUILD_REVISION='release-test')
    def test_readiness_identifies_running_release_and_cannot_be_cached(self):
        response = self.visitor.get('/health/ready')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok', 'revision': 'release-test'})
        self.assertIn('no-store', response['Cache-Control'])


class CapacityConfigTests(SimpleTestCase):
    def test_load_fixtures_refuse_a_production_database(self):
        with patch.dict(os.environ, {'CAPACITY_TEST_MODE': 'true'}), patch(
                'cards.management.commands.prepare_capacity_test.settings') as config:
            config.DATABASES = {'default': {'NAME': 'visiooo'}}
            with self.assertRaises(CommandError):
                call_command('prepare_capacity_test')

    def test_auth_cannot_bypass_limits_when_redis_is_down(self):
        middleware=SensitiveRequestLimit(lambda request: self.fail('authentication must not run'))
        with patch('config.middleware.cache.add',side_effect=RedisConnectionError('offline')):
            response=middleware(RequestFactory().post('/accounts/login'))
        self.assertEqual(response.status_code,503);self.assertEqual(response['Retry-After'],'5')

    def test_worker_configuration_requires_shared_limits_and_bounds_connections(self):
        config=Path(__file__).resolve().parents[1]/'gunicorn.conf.py'
        with patch.dict(os.environ,{'REDIS_URL':'redis://redis:6379/0','WEB_WORKERS':'4','WEB_THREADS':'8'}):
            result=runpy.run_path(str(config));self.assertEqual(result['workers']*result['threads'],32)
        with patch.dict(os.environ,{'REDIS_URL':'','WEB_WORKERS':'4'}),self.assertRaises(ValueError):
            runpy.run_path(str(config))
        with patch.dict(os.environ,{'REDIS_URL':'redis://redis:6379/0','WEB_WORKERS':'16','WEB_THREADS':'32'}),self.assertRaises(ValueError):
            runpy.run_path(str(config))
