import json
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache, caches
from django.test import RequestFactory, SimpleTestCase

from cards.address_search import search


class AddressSearchTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        caches['content'].clear()
        self.factory = RequestFactory()
        self.addCleanup(cache.clear)

    def request(self, query='Москва, Тверская 1'):
        request = self.factory.get('/app/address-search', {'q':query})
        request.user = SimpleNamespace(is_authenticated=True, pk=1)
        return request

    @patch('cards.address_search.urlopen')
    def test_suggestions_are_bounded_normalized_and_cached(self, upstream):
        upstream.return_value.__enter__.return_value.read.return_value = json.dumps({'features':[
            {'geometry':{'coordinates':[37.6,55.7]}, 'properties':{'country':'Россия','state':'Москва','city':'Москва','street':'Тверская','housenumber':'1'}},
            {'geometry':{'coordinates':[300,90]}, 'properties':{'name':'Invalid'}},
        ]}).encode()
        response = search(self.request())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content)['results'], [{'label':'Россия, Москва, Тверская 1','latitude':55.7,'longitude':37.6}])
        self.assertEqual(search(self.request()).content, response.content)
        self.assertEqual(upstream.call_count, 1)
        self.assertTrue(upstream.call_args.args[0].full_url.startswith('https://photon.komoot.io/api/?'))

    @patch('cards.address_search.urlopen', side_effect=OSError('offline'))
    def test_failure_preserves_manual_map_workflow(self, upstream):
        response = search(self.request())
        self.assertEqual(response.status_code, 503)
        self.assertIn('error', json.loads(response.content))

    @patch('cards.address_search.urlopen')
    def test_short_queries_anonymous_users_and_throttle_do_not_reach_provider(self, upstream):
        self.assertEqual(search(self.request('Мо')).status_code, 200)
        request = self.request()
        request.user = AnonymousUser()
        self.assertEqual(search(request).status_code, 302)
        cache.set('address-search-limit:1', 40, 60)
        self.assertEqual(search(self.request()).status_code, 429)
        upstream.assert_not_called()
