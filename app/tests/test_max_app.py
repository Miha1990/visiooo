from datetime import timedelta
from uuid import uuid4

from django.core.cache import caches
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from cards.max_app import card_links
from cards.models import CardTemplate
from cards.services import publish_card, save_card
from tests import test_visual_editor as fixtures


@override_settings(MAX_BOT_USERNAME='VisioooTestBot', MAX_BOT_TOKEN='test-only-max-token', PUBLIC_BASE_URL='https://visiooo.ru')
class MaxAppTests(TestCase):
    setUp = fixtures.VisualEditorTests.setUp

    def publish(self):
        publish_card(self.user, self.card.pk, self.card.draft_version)
        self.card.refresh_from_db()
        return f'/max/cards/{self.card.pk}'

    def test_links_use_stable_id_and_encode_message(self):
        title = 'Анна & партнёры «Визитка»'
        links = card_links(self.card, title)
        launch = f'https://max.ru/VisioooTestBot?startapp=card_{self.card.pk.hex}'
        self.assertEqual(links['launch'], launch)
        self.assertEqual(links['preview_link'], f'https://visiooo.ru/max/share/{self.card.pk}')
        self.assertNotIn('share', links)
        self.card.public_id = 'new-address'
        self.card.save(update_fields=['public_id'])
        self.assertEqual(card_links(self.card, title), links)

    def test_unconfigured_bot_hides_actions_but_entry_still_works(self):
        path = self.publish()
        with override_settings(MAX_BOT_USERNAME=''):
            self.assertEqual(card_links(self.card), {})
            self.assertNotContains(self.client.get('/app/cards'), 'Отправить<br>в MAX')
            self.assertNotContains(Client().get(path), 'data-max-share ')
            self.assertContains(Client().get('/max/app'), 'data-max-entry')
        with override_settings(MAX_BOT_TOKEN=''):
            self.assertNotContains(self.client.get('/app/cards'), 'Отправить<br>в MAX')
            self.assertNotContains(Client().get(path), 'data-max-share ')

    def test_entry_is_public_and_can_be_embedded_only_by_max(self):
        response = Client().get('/max/app')
        self.assertContains(response, 'https://st.max.ru/js/max-web-app.js')
        self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')
        self.assertIn('no-store', response['Cache-Control'])
        self.assertNotIn('X-Frame-Options', response)
        self.assertEqual(response['Content-Security-Policy'], "frame-ancestors 'self' https://max.ru https://*.max.ru")
        self.assertEqual(Client().post('/max/app').status_code, 405)

    def test_view_uses_published_snapshot_and_survives_address_change(self):
        self.card.draft['name'] = 'Опубликованное имя'
        self.card.save(update_fields=['draft'])
        path = self.publish()
        draft = {**self.card.draft, 'name': 'Секретный черновик'}
        save_card(self.user, self.card.pk, self.card.draft_version, draft)
        self.card.public_id = 'changed-address'
        self.card.save(update_fields=['public_id'])
        response = Client().get(path)
        self.assertContains(response, 'Опубликованное имя')
        self.assertNotContains(response, 'Секретный черновик')
        self.assertEqual(self.client.get('/app/cards').context['max_links']['title'], 'Опубликованное имя')
        self.assertContains(response, 'https://visiooo.ru/c/changed-address')
        self.assertContains(response, 'max-app-page')
        self.assertContains(response, 'data-max-share ')
        self.assertNotContains(self.client.get(path), 'owner-preview-nav')
        self.assertNotIn('X-Frame-Options', response)
        self.assertEqual(Client().post(path).status_code, 405)

    def test_dashboard_offers_share_only_for_published_available_card(self):
        self.assertNotContains(self.client.get('/app/cards'), 'Отправить<br>в MAX')
        self.publish()
        self.assertContains(self.client.get('/app/cards'), 'Отправить<br>в MAX')
        self.card.blocked = True
        self.card.save(update_fields=['blocked'])
        self.assertNotContains(self.client.get('/app/cards'), 'Отправить<br>в MAX')

    def test_draft_blocked_deleted_template_and_expired_cards_are_unavailable(self):
        path = f'/max/cards/{self.card.pk}'
        self.assertContains(Client().get(path), 'Визитка недоступна', status_code=404)
        self.publish()
        for field, value in [('blocked', True), ('status', 'draft'), ('status', 'deleted'),
                             ('published_revision', None), ('template', CardTemplate.objects.create(name='Образец'))]:
            original = getattr(self.card, field)
            setattr(self.card, field, value)
            self.card.save(update_fields=[field])
            with self.subTest(field=field, value=value):
                # Even the logged-in owner cannot bypass the publication gate.
                self.assertContains(self.client.get(path), 'Визитка недоступна', status_code=404)
            setattr(self.card, field, original)
            self.card.save(update_fields=[field])
        self.sub.paid_until = timezone.now() - timedelta(days=1)
        self.sub.save()
        self.assertEqual(Client().get(path).status_code, 404)
        self.assertEqual(Client().get(f'/max/cards/{uuid4()}').status_code, 404)

    def test_disabled_owner_is_unavailable(self):
        path = self.publish()
        self.user.is_active = False
        self.user.save(update_fields=['is_active'])
        self.assertEqual(Client().get(path).status_code, 404)

    @override_settings(PUBLIC_CARD_CACHE_TTL=300)
    def test_cached_views_keep_modes_separate_and_recheck_access(self):
        caches['content'].clear()
        self.addCleanup(caches['content'].clear)
        path = self.publish()
        guest = Client()
        normal_path = f'/c/{self.card.public_id}'
        for _ in range(2):
            normal = guest.get(normal_path)
            self.assertNotContains(normal, 'max-app.js')
            self.assertEqual(normal['X-Frame-Options'], 'DENY')
            self.assertContains(guest.get(path), 'max-app.js')
        with override_settings(MAX_BOT_USERNAME='UpdatedBot'):
            self.assertContains(guest.get(path), 'max.ru/UpdatedBot?startapp=')
            self.assertNotContains(guest.get(path), 'max.ru/VisioooTestBot?startapp=')
        self.card.blocked = True
        self.card.save(update_fields=['blocked'])
        self.assertEqual(guest.get(path).status_code, 404)
