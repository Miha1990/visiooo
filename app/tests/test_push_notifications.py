import base64
from datetime import timedelta
import hashlib
import json
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import uuid
from django.core.management import call_command
from django.core.exceptions import ValidationError
from django.test import TestCase, Client, override_settings
from django.utils import timezone
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cards.models import CardChatSettings
from accounts.models import User
from cards.services import create_card, publish_card
from tests import test_card_chat as fixtures
from workspaces.models import Workspace, PushDevice, PushDelivery
from workspaces.push import clean_subscription, enqueue, send_pending, public_key


def browser_subscription(endpoint='https://fcm.googleapis.com/fcm/send/test-device'):
    raw = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
    b64 = lambda data: base64.urlsafe_b64encode(data).decode().rstrip('=')
    return {'endpoint':endpoint,'keys':{'p256dh':b64(raw),'auth':b64(b'1234567890abcdef')}}


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class PushTests(TestCase):
    def setUp(self):
        fixtures.CardChatTests.setUp(self)
        folder = TemporaryDirectory(); self.addCleanup(folder.cleanup)
        override = override_settings(PUSH_VAPID_KEY_FILE=str(Path(folder.name)/'vapid.pem'))
        override.enable(); self.addCleanup(override.disable)
        call_command('init_push',stdout=StringIO())
        self.raw = browser_subscription()
        self.device = PushDevice.objects.create(workspace=self.workspace,**clean_subscription(self.raw))

    post = fixtures.CardChatTests.post
    enable = fixtures.CardChatTests.enable
    send = fixtures.CardChatTests.send

    def prefs(self, **options):
        for key,value in options.items(): setattr(self.workspace,'push_'+key,value)
        self.workspace.save()

    def visit(self, browser=None, **headers):
        return (browser or self.visitor).get(f'/c/{self.card.public_id}',
            HTTP_USER_AGENT=headers.pop('HTTP_USER_AGENT','Mozilla/5.0 Chrome/120 Mobile Android'),**headers)

    def queued(self,kind='visit',key='test-event'):
        self.prefs(**{('visits' if kind=='visit' else kind):True})
        enqueue(self.workspace,kind,key,'Title','Body','/app/cards')
        return PushDelivery.objects.get(event_key=key)

    def test_keys_persist_and_config_never_exposes_private_key(self):
        first = public_key(); self.assertEqual(len(base64.urlsafe_b64decode(first+'=')),65)
        call_command('init_push',stdout=StringIO()); self.assertEqual(public_key(),first)
        response = self.client.get('/app/push/config')
        self.assertEqual(response.json()['publicKey'],first)
        self.assertNotContains(response,'PRIVATE KEY')
        self.assertEqual(Client().get('/app/push/config').status_code,401)
        worker = Client().get('/app/push-worker.js')
        self.assertEqual(worker.status_code,200)
        self.assertEqual(worker['Service-Worker-Allowed'],'/app/')

    def test_checkbox_settings_are_account_wide_versioned_and_hide_unavailable_chat(self):
        self.assertContains(self.client.get('/app/push'),'Посетили визитки')
        self.assertNotContains(self.client.get('/app/push'),'Написали в чат')
        self.assertNotIn('chat',self.client.get('/app/push/config').json()['preferences'])
        response = self.post('/app/push/preferences',{'version':1,'preferences':{'visits':True,'unique':True}})
        self.assertEqual(response.json()['version'],2)
        self.assertEqual(self.post('/app/push/preferences',{'version':1,'preferences':{}}).status_code,409)
        self.assertEqual(self.post('/app/push/preferences',{'version':2,'preferences':{'chat':True}}).status_code,422)
        self.enable()
        self.assertContains(self.client.get('/app/push'),'Написали в чат')
        self.assertEqual(self.post('/app/push/preferences',{'version':2,'preferences':{'chat':True}}).status_code,200)
        self.workspace.refresh_from_db(); self.assertTrue(self.workspace.push_chat)

    def test_subscription_validation_blocks_arbitrary_endpoints_and_bad_keys(self):
        for endpoint in ['http://fcm.googleapis.com/test','https://127.0.0.1/','https://fcm.googleapis.com.evil.test/',
                         'https://fcm.googleapis.com:444/test','https://user:pass@fcm.googleapis.com/test','file:///etc/passwd']:
            with self.assertRaises(ValidationError): clean_subscription(browser_subscription(endpoint))
        raw = browser_subscription(); raw['keys']['auth'] = 'bad'
        self.assertEqual(self.post('/app/push/subscription',{'subscription':raw}).status_code,422)
        for endpoint in ['https://web.push.apple.com/token','https://updates.push.services.mozilla.com/wpush/v2/a']:
            self.assertEqual(clean_subscription(browser_subscription(endpoint))['endpoint'],endpoint)

    def test_subscribe_rebind_requires_keys_and_cancels_old_account_deliveries(self):
        delivery = self.queued()
        other = Workspace.objects.create(owner=User.objects.create_user('push-other@example.test','pw'))
        from workspaces.models import Membership
        Membership.objects.create(workspace=other,user=other.owner)
        self.client.force_login(other.owner)
        changed = browser_subscription(self.raw['endpoint'])
        self.assertEqual(self.post('/app/push/subscription',{'subscription':changed}).status_code,422)
        self.assertEqual(self.post('/app/push/subscription',{'subscription':self.raw}).status_code,200)
        self.device.refresh_from_db(); self.assertEqual(self.device.workspace_id,other.pk)
        with patch('pywebpush.webpush') as transport:
            send_pending(); transport.assert_not_called()
        delivery.refresh_from_db(); self.assertEqual(delivery.status,'canceled')

    def test_unsubscribe_and_csrf_protection(self):
        self.post('/app/push/subscription',{'operation':'unsubscribe','endpoint':self.raw['endpoint']})
        self.device.refresh_from_db(); self.assertFalse(self.device.active)
        other = Client(enforce_csrf_checks=True); other.force_login(self.owner)
        self.assertEqual(other.post('/app/push/subscription',json.dumps({'subscription':self.raw}),content_type='application/json').status_code,403)

    def test_visits_and_unique_events_use_existing_daily_statistics(self):
        self.prefs(visits=True,unique=True)
        self.visit(); self.visit()
        self.assertEqual(PushDelivery.objects.filter(kind='visit').count(),2)
        self.assertEqual(PushDelivery.objects.filter(kind='unique').count(),1)
        card = create_card(self.owner); publish_card(self.owner,card.pk,card.draft_version)
        self.visitor.get(f'/c/{card.public_id}',HTTP_USER_AGENT='Mozilla/5.0 Chrome/120 Mobile Android')
        self.assertEqual(PushDelivery.objects.filter(kind='unique').count(),1)
        self.visit(HTTP_USER_AGENT='Mozilla/5.0 Safari/605 iPhone')
        self.assertEqual(PushDelivery.objects.filter(kind='unique').count(),2)

    def test_owner_bots_prefetch_and_privacy_signals(self):
        self.prefs(visits=True,unique=True)
        self.visit(self.client)
        self.visit(HTTP_USER_AGENT='ExampleBot/1.0')
        self.visit(HTTP_SEC_PURPOSE='prefetch')
        self.assertFalse(PushDelivery.objects.exists())
        self.visit(HTTP_DNT='1')
        self.assertEqual(PushDelivery.objects.filter(kind='visit').count(),1)
        self.assertFalse(PushDelivery.objects.filter(kind='unique').exists())

    def test_chat_notifications_are_transactional_and_do_not_repeat_on_retry(self):
        self.enable(); self.prefs(chat=True)
        key = str(uuid.uuid4())
        self.send('Вопрос',key); self.send('Вопрос',key)
        deliveries = PushDelivery.objects.filter(kind='chat')
        self.assertEqual(deliveries.count(),1)
        self.assertTrue(deliveries.get().payload['url'].startswith('/app/chats?thread='))
        self.assertNotIn('Вопрос',json.dumps(deliveries.get().payload))
        Workspace.objects.filter(pk=self.workspace.pk).update(chat_access_until=timezone.now()-timedelta(seconds=1))
        with patch('pywebpush.webpush') as transport:
            send_pending(); transport.assert_not_called()

    def test_worker_sends_encrypted_transport_and_does_not_repeat_sent_jobs(self):
        delivery = self.queued()
        with patch('pywebpush.webpush') as transport:
            self.assertEqual(send_pending(),(1,0)); self.assertEqual(send_pending(),(0,0))
            self.assertEqual(transport.call_count,1)
            kwargs = transport.call_args.kwargs
            self.assertEqual(kwargs['subscription_info'],self.raw)
            self.assertEqual(kwargs['timeout'],10)
            self.assertEqual(json.loads(kwargs['data'])['workspace'],str(self.workspace.pk))
        delivery.refresh_from_db(); self.assertEqual(delivery.status,'sent')

    def test_real_webpush_signs_and_encrypts_without_external_network(self):
        import http_ece
        import requests
        private = ec.generate_private_key(ec.SECP256R1())
        raw = private.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
        self.device.p256dh = base64.urlsafe_b64encode(raw).decode().rstrip('=')
        self.device.save()
        self.queued()
        response = requests.Response(); response.status_code = 201; response._content = b''
        with patch('requests.post',return_value=response) as network:
            self.assertEqual(send_pending(),(1,0))
            request = network.call_args.kwargs
            self.assertIn('vapid',request['headers']['Authorization'].lower())
            decoded = http_ece.decrypt(request['data'],private_key=private,
                auth_secret=b'1234567890abcdef',version='aes128gcm')
            self.assertEqual(json.loads(decoded)['workspace'],str(self.workspace.pk))

    def test_worker_retries_temporarily_failed_delivery_and_deactivates_gone_subscription(self):
        delivery = self.queued()
        failure = RuntimeError('private endpoint must not appear in stored error')
        with patch('pywebpush.webpush',side_effect=failure): self.assertEqual(send_pending(),(0,1))
        delivery.refresh_from_db(); self.assertEqual(delivery.status,'pending'); self.assertEqual(delivery.attempts,1)
        self.assertNotIn('private endpoint',delivery.error)
        PushDelivery.objects.filter(pk=delivery.pk).update(next_attempt=timezone.now()-timedelta(seconds=1))
        failure.response = SimpleNamespace(status_code=410)
        with patch('pywebpush.webpush',side_effect=failure): self.assertEqual(send_pending(),(0,1))
        self.device.refresh_from_db(); self.assertFalse(self.device.active)
        delivery.refresh_from_db(); self.assertEqual(delivery.status,'failed')

    def test_worker_honors_changed_preferences_and_recovers_expired_leases(self):
        delivery = self.queued()
        Workspace.objects.filter(pk=self.workspace.pk).update(push_visits=False)
        with patch('pywebpush.webpush') as transport:
            send_pending(); transport.assert_not_called()
        delivery.refresh_from_db(); self.assertEqual(delivery.status,'canceled')
        delivery = self.queued(key='new-event')
        PushDelivery.objects.filter(pk=delivery.pk).update(status='sending',lease_until=timezone.now()-timedelta(seconds=1))
        with patch('pywebpush.webpush'): self.assertEqual(send_pending(),(1,0))

    def test_test_notification_only_targets_current_device(self):
        other = PushDevice.objects.create(workspace=self.workspace,**clean_subscription(browser_subscription('https://fcm.googleapis.com/fcm/send/second')))
        self.post('/app/push/subscription',{'operation':'test','endpoint':self.raw['endpoint']})
        self.assertEqual(PushDelivery.objects.count(),1)
        self.assertEqual(PushDelivery.objects.get().device_id,self.device.pk)
