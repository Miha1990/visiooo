from datetime import timedelta
import hashlib
import hmac
from io import BytesIO
from html import unescape
import json
import time
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from django.core.cache import cache, caches
from django.test import Client, TestCase, SimpleTestCase, override_settings
from django.utils import timezone
from django.utils.html import strip_tags
from PIL import Image

from cards.max_bot import MaxError, send_card, verified_user, response_error
from cards.max_preview import artwork
from cards.services import publish_card, save_card
from tests import test_visual_editor as fixtures

TOKEN = 'test-token-never-used-with-real-max'


def signed_data(*, user_id=123, timestamp=None, token=TOKEN, **extra):
    values = {'user': json.dumps({'id': user_id}, separators=(',', ':')),
              'auth_date': str(int(time.time()) if timestamp is None else timestamp), **extra}
    check = '\n'.join(f'{key}={value}' for key, value in sorted(values.items()))
    secret = hmac.new(b'WebAppData', token.encode(), hashlib.sha256).digest()
    signature = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode({**values, 'hash': signature})


@override_settings(MAX_BOT_TOKEN=TOKEN)
class MaxIdentityTests(SimpleTestCase):
    def test_valid_signature_identifies_only_signed_user(self):
        self.assertEqual(verified_user(signed_data(user_id=876)), 876)

    def test_forgery_wrong_bot_duplicates_expiry_and_bad_ids_are_rejected(self):
        raw = signed_data()
        for value in [None, '', raw.replace('123', '456'), raw + '&hash=evil', raw + '&user=x',
                      signed_data(token='another-bot'), signed_data(timestamp=int(time.time()) - 3601),
                      signed_data(timestamp=int(time.time()) + 120), signed_data(user_id=True),
                      signed_data(user_id='123'), signed_data(user_id=-1), 'x' * 17000]:
            with self.subTest(value=str(value)[:50]), self.assertRaises(MaxError):
                verified_user(value)

    def test_missing_dialog_offers_start_but_missing_app_retains_actual_error(self):
        for code in ('chat.not.found', 'user.not.found', 'recipient.not.found'):
            error = HTTPError('https://api', 404, 'not found', {}, BytesIO(json.dumps({'code': code}).encode()))
            result = response_error(error)
            self.assertEqual(result.code, 'start_bot')
            self.assertIn('«Начать»', str(result))
        error = HTTPError('https://api', 404, 'not found', {}, BytesIO(b'{"code":"app.not.found"}'))
        result = response_error(error)
        self.assertEqual(result.code, 'max_http_404')
        self.assertIn('app.not.found', str(result))

    def test_response_body_and_credentials_are_never_logged_or_shown(self):
        for code in (TOKEN, 'bad\ncode', None, 'x' * 81):
            raw = json.dumps({'code': code, 'message': TOKEN, 'Authorization': TOKEN}).encode()
            error = HTTPError('https://api', 404, TOKEN, {}, BytesIO(raw))
            with self.assertLogs('cards.max_bot', level='WARNING') as logs:
                result = response_error(error)
            self.assertNotIn(TOKEN, str(result))
            self.assertNotIn(TOKEN, '\n'.join(logs.output))
        for raw in (b'<html>not found</html>', b'x' * 8193, b'[]'):
            error = HTTPError('https://api', 404, 'not found', {}, BytesIO(raw))
            self.assertEqual(response_error(error).code, 'max_http_404')


@override_settings(MAX_BOT_USERNAME='VisioooTestBot', MAX_BOT_TOKEN=TOKEN,
                   PUBLIC_BASE_URL='https://visiooo.ru')
class MaxRichShareTests(TestCase):
    setUp = fixtures.VisualEditorTests.setUp

    def publish(self):
        publish_card(self.user, self.card.pk, self.card.draft_version)
        self.card.refresh_from_db()
        cache.clear()
        caches['content'].clear()
        self.addCleanup(cache.clear)
        self.addCleanup(caches['content'].clear)
        return f'/max/cards/{self.card.pk}/share'

    def post(self, url, data=None):
        return Client(enforce_csrf_checks=True).post(url, data=json.dumps(data or {'initData': signed_data()}), content_type='application/json')

    @patch('cards.max_bot.send_card', return_value='mid.prepared')
    def test_prepare_sends_only_to_signed_user_and_reuses_message(self, send):
        url = self.publish()
        response = self.post(url, {'initData': signed_data(user_id=456), 'user_id': 999, 'chat_id': 888})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'mid': 'mid.prepared', 'chatType': 'DIALOG'})
        self.assertEqual(send.call_args.args[0], 456)
        self.assertEqual(send.call_args.args[1].pk, self.card.pk)
        self.assertIn('no-store', response['Cache-Control'])
        self.assertEqual(self.post(url, {'initData': signed_data(user_id=456)}).status_code, 200)
        send.assert_called_once()
        self.assertEqual(Client().get(url).status_code, 405)

    @patch('cards.max_bot.send_card')
    def test_untrusted_session_and_private_cards_never_send(self, send):
        url = self.publish()
        self.assertEqual(self.post(url, {'initData': 'user=123&hash=forged'}).status_code, 403)
        for field, value in [('blocked', True), ('status', 'draft')]:
            original = getattr(self.card, field)
            setattr(self.card, field, value); self.card.save(update_fields=[field])
            self.assertEqual(self.post(url).status_code, 404)
            setattr(self.card, field, original); self.card.save(update_fields=[field])
        self.sub.paid_until = timezone.now() - timedelta(days=1); self.sub.save()
        self.assertEqual(self.post(url).status_code, 404)
        send.assert_not_called()

    @patch('cards.max_bot.send_card', return_value='mid.first')
    def test_cached_message_does_not_bypass_publication_or_leak_between_users(self, send):
        url = self.publish()
        self.assertEqual(self.post(url).status_code, 200)
        self.assertEqual(self.post(url, {'initData': signed_data(user_id=456)}).status_code, 200)
        self.assertEqual(send.call_count, 2)
        self.card.blocked = True; self.card.save(update_fields=['blocked'])
        self.assertEqual(self.post(url).status_code, 404)
        self.assertEqual(send.call_count, 2)

    @patch('cards.max_bot.send_card')
    def test_unconfigured_and_non_https_service_do_not_send(self, send):
        url = self.publish()
        for config in [dict(MAX_BOT_TOKEN=''), dict(PUBLIC_BASE_URL='http://localhost:8000')]:
            with override_settings(**config):
                self.assertEqual(self.post(url).status_code, 503)
        self.assertEqual(Client().post(url).status_code, 400)
        self.assertEqual(Client().post(url, '[]', content_type='application/json').status_code, 400)
        self.assertEqual(Client().post(url, 'x' * 32769, content_type='application/json').status_code, 400)
        send.assert_not_called()

    @patch('cards.max_bot.send_card')
    def test_concurrent_requests_and_rate_limits_do_not_send(self, send):
        url = self.publish()
        cache.add('max-share-lock:123', True, 30)
        self.assertEqual(self.post(url).status_code, 429)
        cache.delete('max-share-lock:123')
        cache.set('max-share-limit:123', 10, 60)
        self.assertEqual(self.post(url).status_code, 429)
        send.assert_not_called()

    @patch('cards.max_bot.build_opener')
    def test_api_payload_contains_real_photo_and_named_caption_link_without_keyboard(self, opener):
        self.card.draft['name'] = 'Анна <дизайнер> & партнёры'
        self.card.save(update_fields=['draft'])
        self.publish()
        self.card.draft['name'] = 'Secret draft'
        save_card(self.user, self.card.pk, self.card.draft_version, self.card.draft)
        response = MagicMock()
        launch = f'https://max.ru/VisioooTestBot?startapp=card_{self.card.pk.hex}'
        response.read.return_value = json.dumps({'message': {'body': {'mid': 'mid.real',
            'attachments': [{'type': 'image', 'payload': {'token': 'photo-token'}}],
            'markup': [{'type': 'link', 'url': launch}]}}}).encode()
        opener.return_value.open.return_value.__enter__.return_value = response
        self.assertEqual(send_card(123, self.card), 'mid.real')
        request = opener.return_value.open.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(request.full_url, 'https://platform-api2.max.ru/messages?user_id=123')
        self.assertEqual(request.get_header('Authorization'), TOKEN)
        self.assertNotIn(TOKEN, request.full_url)
        self.assertNotIn('Secret draft', request.data.decode())
        self.assertEqual(payload['format'], 'html')
        self.assertIn('&lt;дизайнер&gt; &amp; партнёры', payload['text'])
        self.assertEqual(unescape(strip_tags(payload['text'])), 'Анна <дизайнер> & партнёры\n\nОткрыть визитку')
        self.assertNotIn('https://', strip_tags(payload['text']))
        self.assertIn(f'<a href="{launch}">Открыть визитку</a>', payload['text'])
        self.assertEqual(len(payload['attachments']), 1)
        self.assertEqual(payload['attachments'][0]['type'], 'image')
        self.assertIn(f'/max/cards/{self.card.pk}/preview.png?revision=', payload['attachments'][0]['payload']['url'])
        self.assertNotIn('inline_keyboard', request.data.decode())

    @patch('cards.max_bot.build_opener')
    def test_api_success_without_real_photo_or_caption_link_cannot_be_forwarded(self, opener):
        self.publish()
        launch = f'https://max.ru/VisioooTestBot?startapp=card_{self.card.pk.hex}'
        image = {'type': 'image', 'payload': {'token': 'photo-token'}}
        link = {'type': 'link', 'url': launch}
        for attachments, markup in [([], []), ([image], []), ([], [link]),
                                    ([{'type': 'image', 'payload': {}}], [link]),
                                    ([image], [{'type': 'link', 'url': 'https://another.test'}])]:
            response = MagicMock()
            response.read.return_value = json.dumps({'message': {'body': {
                'mid': 'mid.incomplete', 'text': 'Only a name', 'attachments': attachments, 'markup': markup}}}).encode()
            opener.return_value.open.return_value.__enter__.return_value = response
            with self.subTest(attachments=attachments, markup=markup), self.assertRaises(MaxError) as caught:
                send_card(123, self.card)
            self.assertEqual(caught.exception.code, 'max_card_incomplete')

    @patch('cards.max_bot.build_opener')
    def test_name_only_upstream_message_never_returns_a_forwardable_id(self, opener):
        url = self.publish()
        response = MagicMock()
        response.read.return_value = b'{"message":{"body":{"mid":"mid.name-only","text":"Name"}}}'
        opener.return_value.open.return_value.__enter__.return_value = response
        result = self.post(url)
        self.assertEqual(result.status_code, 502)
        self.assertEqual(result.json()['code'], 'max_card_incomplete')
        self.assertNotIn('mid', result.json())

    @patch('cards.max_bot.build_opener')
    def test_api_errors_are_localized_without_exposing_credentials(self, opener):
        self.publish()
        for error, code in [(HTTPError('https://api', 403, 'forbidden', {}, None), 'start_bot'),
                            (HTTPError('https://api', 401, TOKEN, {}, None), 'bot_auth'),
                            (URLError(TOKEN), 'max_connection')]:
            opener.return_value.open.side_effect = error
            with self.assertRaises(MaxError) as caught:
                send_card(123, self.card)
            self.assertEqual(caught.exception.code, code)
            self.assertNotIn(TOKEN, str(caught.exception))

    def test_preview_uses_snapshot_and_rechecks_access_after_caching(self):
        self.card.draft['name'] = 'Анна Дизайнер'
        self.card.save(update_fields=['draft'])
        self.publish()
        path = f'/max/cards/{self.card.pk}/preview.png'
        first = Client().get(path)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first['Content-Type'], 'image/png')
        with Image.open(BytesIO(first.content)) as image:
            self.assertEqual(image.width, 840)
            self.assertGreaterEqual(image.height, 240)
        draft = {**self.card.draft, 'name': 'НЕОПУБЛИКОВАННОЕ ИМЯ'}
        save_card(self.user, self.card.pk, self.card.draft_version, draft)
        caches['content'].clear()
        self.assertEqual(Client().get(path).content, first.content)
        self.card.blocked = True; self.card.save(update_fields=['blocked'])
        self.assertEqual(Client().get(path).status_code, 404)

    def test_preview_loads_published_photo_and_handles_long_cyrillic_names(self):
        from cards.images import upload_avatar
        from tests.test_images import photo
        upload_avatar(self.user, self.card.pk, self.card.draft_version, photo())
        self.card.refresh_from_db()
        self.publish()
        image = artwork(self.card)
        self.card.published_revision.content['name'] = 'Оченьдлинноеимябезпробелов' * 8
        changed = artwork(self.card)
        self.assertNotEqual(image, changed)
        with Image.open(BytesIO(changed)) as result:
            self.assertEqual(result.width, 840)
            self.assertGreaterEqual(result.height, 240)

    def test_snapshot_contains_header_and_avatar_from_published_design(self):
        from copy import deepcopy
        from cards.designs import DEFAULT
        from cards.models import TemplatePhoto
        design = deepcopy(DEFAULT)
        design['images'] = {}
        for slot, color in [('header', '#e42319'), ('avatar', '#144be3')]:
            output = BytesIO()
            Image.new('RGB', (400, 200), color).save(output, 'WEBP', lossless=True)
            photo = TemplatePhoto.objects.create(name=slot, image=output.getvalue())
            design['images'][slot] = str(photo.pk)
        self.card.draft.update(design=design, name='Published profile', title='Designer')
        self.card.save(update_fields=['draft'])
        self.publish()
        with Image.open(BytesIO(artwork(self.card))) as image:
            pixels = list(image.convert('RGB').getdata())
            self.assertGreater(sum(r > 200 and g < 80 and b < 80 for r, g, b in pixels), 5000)
            self.assertGreater(sum(b > 180 and r < 80 and g < 120 for r, g, b in pixels), 5000)

    @patch('cards.max_preview.artwork', side_effect=RuntimeError('test failure'))
    def test_snapshot_failure_releases_render_lock_and_returns_retry(self, render):
        self.publish()
        with self.assertLogs('cards.max_app', level='ERROR'):
            response = Client().get(f'/max/cards/{self.card.pk}/preview.png')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response['Retry-After'], '5')
        self.assertIsNone(cache.get('max-profile-render-lock'))

    @patch('cards.max_preview.artwork')
    def test_busy_renderer_does_not_spawn_another_browser(self, render):
        self.publish()
        cache.set('max-profile-render-lock', 'another-process', 30)
        response = Client().get(f'/max/cards/{self.card.pk}/preview.png')
        self.assertEqual(response.status_code, 503)
        render.assert_not_called()
        self.assertEqual(cache.get('max-profile-render-lock'), 'another-process')

    def test_ui_routes_browser_sharing_into_max_and_keeps_secret_off_page(self):
        self.publish()
        launch = f'https://max.ru/VisioooTestBot?startapp=share_{self.card.pk.hex}'
        self.assertContains(self.client.get('/app/cards'), launch)
        page = Client().get(f'/max/cards/{self.card.pk}')
        self.assertContains(page, 'Подготовить карточку')
        self.assertContains(page, 'data-max-prepare=')
        self.assertNotContains(page, 'Отправить ссылкой')
        self.assertNotContains(page, 'max.ru/:share')
        self.assertNotContains(page, TOKEN)

    def test_clickable_preview_has_published_metadata_and_fixed_mini_app_target(self):
        self.card.draft['name'] = 'Анна <дизайнер>'
        self.card.save(update_fields=['draft'])
        self.publish()
        path = f'/max/share/{self.card.pk}'
        draft = {**self.card.draft, 'name': 'НЕОПУБЛИКОВАННОЕ ИМЯ'}
        save_card(self.user, self.card.pk, self.card.draft_version, draft)
        response = Client().get(path, {'url': 'https://evil.test'}, HTTP_USER_AGENT='MAX link preview')
        self.assertContains(response, 'property="og:title" content="Анна &lt;дизайнер&gt;"')
        self.assertContains(response, f'property="og:image" content="https://visiooo.ru/max/cards/{self.card.pk}/preview.png?revision=')
        self.assertContains(response, f'href="https://max.ru/VisioooTestBot?startapp=card_{self.card.pk.hex}"')
        self.assertContains(response, 'max-share-preview.js')
        self.assertNotContains(response, 'НЕОПУБЛИКОВАННОЕ ИМЯ')
        self.assertNotContains(response, 'evil.test')
        self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')
        self.assertIn('no-store', response['Cache-Control'])
        self.card.blocked = True; self.card.save(update_fields=['blocked'])
        self.assertEqual(Client().get(path).status_code, 404)

    @patch('cards.max_bot.send_card', return_value='mid.photo-with-caption-link')
    def test_cached_name_only_preview_is_not_reused_for_new_caption_format(self, send):
        from django.utils.crypto import salted_hmac
        url = self.publish()
        for namespace in ('max-share-message', 'max-share-preview-v2'):
            old_identity = salted_hmac(namespace, f'123:{self.card.published_revision_id}:VisioooTestBot:{TOKEN}').hexdigest()
            cache.set('max-message:' + old_identity, 'mid.old-name-only', 300)
        self.assertEqual(self.post(url).json()['mid'], 'mid.photo-with-caption-link')
        send.assert_called_once()
