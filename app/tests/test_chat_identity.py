import json
import time
import uuid

from django.test import Client, TestCase, RequestFactory, override_settings

from cards.chat_identity import COOKIE, MAX_AGE, recovery_cipher
from cards.models import CardChatThread, CardChatMessage
from cards.services import create_card, publish_card
from tests import test_card_chat as chat_tests


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ChatIdentityTests(TestCase):
    setUp = chat_tests.CardChatTests.setUp
    enable = chat_tests.CardChatTests.enable
    send = chat_tests.CardChatTests.send
    post = chat_tests.CardChatTests.post

    def started(self):
        self.enable()
        self.visitor.get(self.public)
        data = self.post(self.public, {'message': 'доставка', 'name': 'Посетитель MAX',
                                      'requestId': str(uuid.uuid4())}, self.visitor).json()
        return data, data['visitorRecoveryToken']

    def test_cookie_loss_recovers_history_and_name_without_creating_a_second_thread(self):
        original, recovery = self.started()
        cookie = self.visitor.cookies[COOKIE].value
        del self.visitor.cookies[COOKIE]
        response = self.visitor.get(self.public, HTTP_X_CHAT_RECOVERY=recovery)
        data = response.json()
        self.assertEqual(data['id'], original['id'])
        self.assertEqual(data['messages'], original['messages'])
        self.assertEqual(data['name'], 'Посетитель MAX')
        self.assertEqual(response.cookies[COOKIE].value, cookie)
        self.assertTrue(response.cookies[COOKIE]['httponly'])
        self.assertEqual(data['visitorRecoveryToken'], recovery)
        self.assertEqual(CardChatThread.objects.count(), 1)
        sent = self.send('срочная доставка').json()
        self.assertEqual(sent['id'], original['id'])

    def test_valid_cookie_has_priority_over_an_unrelated_saved_recovery(self):
        original, _ = self.started()
        other = Client().get(self.public).json()['visitorRecoveryToken']
        result = self.visitor.get(self.public, HTTP_X_CHAT_RECOVERY=other).json()
        self.assertEqual(result['id'], original['id'])

    def test_signature_tampering_expiry_and_unsigned_identity_cannot_read_history(self):
        original, recovery = self.started()
        for invalid in [recovery + 'x', original['id'], self.visitor.cookies[COOKIE].value, 'x' * 3000]:
            data = Client().get(self.public, HTTP_X_CHAT_RECOVERY=invalid).json()
            self.assertIsNone(data['id'])
            self.assertEqual(data['messages'], [])
        cipher = recovery_cipher(RequestFactory().get('/'), self.workspace)
        expired = 'v1.' + cipher.encrypt_at_time(self.visitor.cookies[COOKIE].value.encode(),
                                                 int(time.time()) - MAX_AGE - 1).decode()
        self.assertIsNone(Client().get(self.public, HTTP_X_CHAT_RECOVERY=expired).json()['id'])

    @override_settings(ALLOWED_HOSTS=['testserver', 'other.example.test'])
    def test_recovery_is_bound_to_account_and_origin_but_shared_between_its_cards(self):
        original, recovery = self.started()
        card = create_card(self.owner)
        publish_card(self.owner, card.pk, card.draft_version)
        result = Client().get(f'/c/{card.public_id}/chat', HTTP_X_CHAT_RECOVERY=recovery).json()
        self.assertEqual(result['id'], original['id'])
        result = Client().get(self.public, HTTP_HOST='other.example.test', HTTP_X_CHAT_RECOVERY=recovery).json()
        self.assertIsNone(result['id'])
        request = RequestFactory().get('/')
        from types import SimpleNamespace
        wrong_scope = 'v1.' + recovery_cipher(request, SimpleNamespace(pk='another-account')).encrypt(
            self.visitor.cookies[COOKIE].value.encode()).decode()
        result = Client().get(self.public, HTTP_X_CHAT_RECOVERY=wrong_scope).json()
        self.assertIsNone(result['id'])

    def test_cookieless_post_can_resume_but_still_requires_standard_csrf(self):
        original, recovery = self.started()
        del self.visitor.cookies[COOKIE]
        body = json.dumps({'message': 'срочная доставка', 'requestId': str(uuid.uuid4())})
        result = self.visitor.post(self.public, body, content_type='application/json', HTTP_X_CHAT_RECOVERY=recovery)
        self.assertEqual(result.status_code, 403)
        result = self.visitor.post(self.public, body, content_type='application/json', HTTP_X_CHAT_RECOVERY=recovery,
                                   HTTP_X_CSRFTOKEN=self.visitor.cookies['csrftoken'].value)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['id'], original['id'])
        self.assertEqual(CardChatThread.objects.count(), 1)

    def test_read_receipt_uses_recovered_identity_and_card_permissions_still_apply(self):
        original, recovery = self.started()
        thread = CardChatThread.objects.get()
        self.post('/app/chats/' + original['id'], {'operation': 'reply', 'message': 'Ответ владельца',
                                                   'requestId': str(uuid.uuid4())})
        thread.refresh_from_db()
        del self.visitor.cookies[COOKIE]
        response = self.visitor.post(self.public + '/read', json.dumps({'seq': thread.last_seq}),
            content_type='application/json', HTTP_X_CHAT_RECOVERY=recovery,
            HTTP_X_CSRFTOKEN=self.visitor.cookies['csrftoken'].value)
        self.assertEqual(response.status_code, 200)
        thread.refresh_from_db()
        self.assertEqual(thread.visitor_read, thread.last_seq)
        self.card.blocked = True
        self.card.save(update_fields=['blocked'])
        self.assertEqual(self.visitor.get(self.public, HTTP_X_CHAT_RECOVERY=recovery).status_code, 404)

    def test_recovery_credentials_never_contain_names_messages_or_thread_ids(self):
        original, recovery = self.started()
        self.assertNotIn(self.visitor.cookies[COOKIE].value, recovery)
        self.assertNotIn(original['id'], recovery)
        self.assertNotIn('Посетитель MAX', recovery)
        self.assertNotIn('доставка', recovery)
        self.assertEqual(CardChatMessage.objects.filter(role='VISITOR').count(), 1)

    @override_settings(MAX_BOT_TOKEN='chat-test-max-token', MAX_BOT_USERNAME='visiooo_test_bot')
    def test_verified_max_user_recovers_same_thread_without_any_browser_storage(self):
        from tests.test_max_rich_share import signed_data
        self.enable()
        signed = signed_data(user_id=845, token='chat-test-max-token')
        first = Client(enforce_csrf_checks=True)
        # A verified MAX launch replaces CSRF cookies only for public chat endpoints.
        result = first.post(self.public, json.dumps({'message': 'доставка', 'name': 'MAX Visitor',
            'requestId': str(uuid.uuid4())}), content_type='application/json', HTTP_X_CHAT_MAX_INIT_DATA=signed)
        self.assertEqual(result.status_code, 200)
        original = result.json()
        reopened = Client(enforce_csrf_checks=True)
        data = reopened.get(self.public, HTTP_X_CHAT_MAX_INIT_DATA=signed).json()
        self.assertEqual(data['id'], original['id'])
        self.assertEqual(data['messages'], original['messages'])
        self.assertEqual(data['name'], 'MAX Visitor')
        self.assertEqual(CardChatThread.objects.count(), 1)
        # A different verified person on the same device must not inherit history.
        other_user = signed_data(user_id=846, token='chat-test-max-token')
        self.assertIsNone(reopened.get(self.public, HTTP_X_CHAT_MAX_INIT_DATA=other_user).json()['id'])

    @override_settings(MAX_BOT_TOKEN='chat-test-max-token', MAX_BOT_USERNAME='visiooo_test_bot')
    def test_invalid_max_identity_never_bypasses_csrf_or_exposes_messages(self):
        from tests.test_max_rich_share import signed_data
        self.enable()
        for invalid in [signed_data(user_id=845, token='wrong-token'),
                        signed_data(user_id=845, token='chat-test-max-token', timestamp=int(time.time()) - 3601),
                        '{"id":845}', 'bad']:
            for method in ('get', 'post'):
                client = Client(enforce_csrf_checks=True)
                if method == 'get':
                    result = client.get(self.public, HTTP_X_CHAT_MAX_INIT_DATA=invalid)
                else:
                    result = client.post(self.public, json.dumps({'message': 'Hello', 'requestId': str(uuid.uuid4())}),
                                         content_type='application/json', HTTP_X_CHAT_MAX_INIT_DATA=invalid)
                self.assertEqual(result.status_code, 403)
        self.assertFalse(CardChatThread.objects.exists())
        self.assertIsNone(Client().get(self.public + '?max_user_id=845').json()['id'])

    @override_settings(MAX_BOT_TOKEN='chat-test-max-token', MAX_BOT_USERNAME='visiooo_test_bot')
    def test_max_read_receipts_work_without_cookies_and_never_grant_owner_access(self):
        from tests.test_max_rich_share import signed_data
        self.enable()
        signed = signed_data(user_id=845, token='chat-test-max-token')
        client = Client(enforce_csrf_checks=True)
        data = client.post(self.public, json.dumps({'message': 'доставка', 'requestId': str(uuid.uuid4())}),
                           content_type='application/json', HTTP_X_CHAT_MAX_INIT_DATA=signed).json()
        client.cookies.clear()
        result = client.post(self.public + '/read', json.dumps({'seq': data['lastSeq']}),
                             content_type='application/json', HTTP_X_CHAT_MAX_INIT_DATA=signed)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(CardChatThread.objects.get().visitor_read, data['lastSeq'])
        self.assertEqual(client.get('/app/chats', HTTP_X_CHAT_MAX_INIT_DATA=signed).status_code, 302)
