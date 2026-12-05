import importlib.util
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

spec = importlib.util.spec_from_file_location('release_smoke', Path(__file__).parents[1] / 'release_smoke.py')
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


class ReleaseSmokeTests(unittest.TestCase):
    def setUp(self):
        self.fail_path = None
        self.wrong_script = False
        self.redirect_path = None
        self.requested = []
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                fixture.requested.append((self.path, self.headers.get('Host')))
                if self.path == fixture.redirect_path:
                    self.send_response(302)
                    self.send_header('Location', 'https://external.invalid/')
                    self.end_headers()
                    return
                if self.path == fixture.fail_path:
                    self.send_response(502)
                    self.end_headers()
                    return
                if self.path == '/health/ready':
                    mime, body = 'application/json', json.dumps({'status': 'ok', 'revision': 'release-test'})
                elif self.path == '/manifest.webmanifest':
                    mime, body = 'application/manifest+json', json.dumps({'icons': [{'src': '/static/icon.png'}], 'start_url': '/'})
                elif self.path == '/static/app.css':
                    mime, body = 'text/css', 'body { margin: 0; }'
                elif self.path == '/static/app.js':
                    mime, body = ('text/html', '<html>fallback</html>') if fixture.wrong_script else ('text/javascript', 'window.ready = true;')
                else:
                    mime, body = 'text/html', '<link rel="stylesheet" href="/static/app.css"><script src="/static/app.js"></script><script src="https://external.invalid/vendor.js"></script>'
                self.send_response(200)
                self.send_header('Content-Type', mime)
                self.end_headers()
                self.wfile.write(body.encode())

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}'

    def test_checks_pages_unique_local_assets_and_requested_revision(self):
        self.assertEqual(smoke.check_release(self.url, 'visiooo.ru', 'release-test'), 2)
        paths = [path for path, _ in self.requested]
        self.assertEqual(paths.count('/static/app.js'), 1)
        self.assertEqual(len(paths), 8)
        self.assertTrue(all(host == 'visiooo.ru' for _, host in self.requested))

    def test_wrong_version_fails_before_successful_but_stale_pages_are_accepted(self):
        with self.assertRaisesRegex(ValueError, 'другая версия'):
            smoke.check_release(self.url, revision='old-release')
        self.assertEqual(len(self.requested), 1)

    def test_bad_gateway_or_missing_static_fails_the_release(self):
        for path in ['/accounts/login', '/static/app.css']:
            self.fail_path = path
            with self.subTest(path=path), self.assertRaises(smoke.URLError):
                smoke.check_release(self.url)

    def test_html_instead_of_script_fails_the_release(self):
        self.wrong_script = True
        with self.assertRaises(ValueError):
            smoke.check_release(self.url)

    def test_unexpected_redirect_fails_without_following_external_links(self):
        self.redirect_path = '/accounts/login'
        with self.assertRaises(smoke.URLError):
            smoke.check_release(self.url)
        self.assertEqual(self.requested[-1][0], '/accounts/login')

    def test_rejects_non_root_or_non_http_targets(self):
        for url in ['file:///tmp/test', self.url + '/app', self.url + '/?test=1']:
            with self.subTest(url=url), self.assertRaises(ValueError):
                smoke.check_release(url)
