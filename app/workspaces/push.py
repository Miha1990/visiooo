"""Durable Web Push outbox. Public requests only enqueue, never contact providers."""
import base64
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import uuid
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction, connection
from django.db.models import Q
from django.utils import timezone
from .models import Workspace, PushDevice, PushDelivery


def key_file():
    return Path(settings.PUSH_VAPID_KEY_FILE)


def public_key():
    if not key_file().is_file():
        return ''
    from cryptography.hazmat.primitives import serialization
    key = serialization.load_pem_private_key(key_file().read_bytes(),password=None)
    raw = key.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip('=')


def clean_subscription(raw):
    if not isinstance(raw,dict) or not isinstance(raw.get('endpoint'),str) or not isinstance(raw.get('keys'),dict):
        raise ValidationError('Не удалось прочитать подписку устройства.')
    endpoint = raw['endpoint']
    try:
        parsed = urlsplit(endpoint)
        host = parsed.hostname or ''
        trusted = host in ('fcm.googleapis.com','android.googleapis.com','updates.push.services.mozilla.com') or any(
            host.endswith(suffix) and host != suffix[1:] for suffix in ('.push.apple.com','.push.services.mozilla.com','.notify.windows.com','.notify.live.net'))
        if not trusted or parsed.scheme != 'https' or parsed.port not in (None,443) or parsed.username or parsed.password or parsed.fragment or len(endpoint)>2048 or re.search(r'[\s\\]',endpoint):
            raise ValueError
        decoded = {}
        for key in ('auth','p256dh'):
            value = raw['keys'].get(key)
            if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_-]+={0,2}',value) or len(value)>120:
                raise ValueError
            decoded[key] = base64.urlsafe_b64decode(value+'='*((-len(value))%4))
        if len(decoded['auth']) != 16 or len(decoded['p256dh']) != 65:
            raise ValueError
        from cryptography.hazmat.primitives.asymmetric import ec
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),decoded['p256dh'])
    except (ValueError,TypeError):
        raise ValidationError('Браузер вернул некорректную подписку push-уведомлений.')
    return {'endpoint':endpoint,'endpoint_hash':hashlib.sha256(endpoint.encode()).hexdigest(),
            'auth':base64.urlsafe_b64encode(decoded['auth']).decode().rstrip('='),
            'p256dh':base64.urlsafe_b64encode(decoded['p256dh']).decode().rstrip('=')}


def wanted(workspace, kind):
    return workspace.owner.is_active and (kind == 'test' or getattr(workspace,'push_'+('visits' if kind=='visit' else kind),False)) and (kind != 'chat' or workspace.chat_available)


def enqueue(workspace, kind, event_key, title, body, url, *, expires_at=None):
    # Do not query devices for owners who have not selected this event.
    if kind != 'test' and not getattr(workspace,'push_'+('visits' if kind=='visit' else kind),False):
        return
    if kind == 'chat' and not workspace.chat_available:
        return
    payload = {'title':title,'body':body,'url':url,'workspace':str(workspace.pk),'tag':event_key,'kind':kind}
    if expires_at is not None:
        payload['expiresAt'] = expires_at.isoformat()
    for device_id in PushDevice.objects.filter(workspace=workspace,active=True).values_list('pk',flat=True)[:20]:
        PushDelivery.objects.get_or_create(device_id=device_id,event_key=event_key,
            defaults={'workspace':workspace,'kind':kind,'payload':payload})


def visit_event(card, day, unique_key=None):
    workspace = card.workspace
    if workspace.push_visits:
        enqueue(workspace,'visit','visit:'+uuid.uuid4().hex,'Посетили визитку',
                'Открыли одну из ваших визиток.',f'/app/analytics?card={card.pk}')
    if workspace.push_unique and unique_key:
        enqueue(workspace,'unique',f'unique:{day}:{unique_key}','Новый уникальный посетитель',
                'Первое посещение вашего аккаунта за сегодня.',f'/app/analytics?card={card.pk}')


def chat_event(workspace, message):
    enqueue(workspace,'chat','chat:'+str(message.pk),'Написали в чат',
            'Получено новое сообщение от посетителя.',f'/app/chats?thread={message.thread_id}')


def send_pending(limit=50):
    from pywebpush import webpush
    sent = failed = 0
    if not key_file().is_file():
        return sent,failed
    for _ in range(limit):
        now = timezone.now()
        with transaction.atomic():
            query = PushDelivery.objects.filter(Q(status='pending',next_attempt__lte=now) | Q(status='sending',lease_until__lte=now)).order_by('pk')
            delivery = query.select_for_update(skip_locked=connection.features.has_select_for_update_skip_locked).first()
            if delivery is None:
                break
            delivery.status = 'sending'; delivery.lease_until = now+timedelta(minutes=2); delivery.attempts += 1
            delivery.save(update_fields=['status','lease_until','attempts'])
        device = PushDevice.objects.select_related('workspace__owner').filter(pk=delivery.device_id).first()
        if device is None:
            continue
        if delivery.kind in ('booking','reminder') and not delivery.event_key.startswith('cancel:'):
            from .models import Appointment
            item = Appointment.objects.select_related('slot').filter(pk=delivery.event_key.split(':')[-1],workspace_id=delivery.workspace_id).first()
            if item is None or item.status != 'confirmed' or item.slot.start <= now:
                PushDelivery.objects.filter(pk=delivery.pk).update(status='canceled',finished_at=now,lease_until=None)
                continue
        if delivery.attempts > 5:
            PushDelivery.objects.filter(pk=delivery.pk).update(status='failed',finished_at=now,lease_until=None,error='Delivery retry limit reached')
            continue
        if not device.active or device.workspace_id != delivery.workspace_id or not wanted(device.workspace,delivery.kind) or delivery.created_at < now-timedelta(days=1):
            PushDelivery.objects.filter(pk=delivery.pk).update(status='canceled',finished_at=now,lease_until=None)
            continue
        ttl = 3600
        if delivery.payload.get('expiresAt'):
            from django.utils.dateparse import parse_datetime
            expiry = parse_datetime(delivery.payload['expiresAt'])
            if expiry is None or expiry <= timezone.now():
                PushDelivery.objects.filter(pk=delivery.pk).update(status='canceled',finished_at=now,lease_until=None)
                continue
            ttl = min(ttl,max(1,int((expiry-timezone.now()).total_seconds())))
        try:
            webpush(subscription_info={'endpoint':device.endpoint,'keys':{'p256dh':device.p256dh,'auth':device.auth}},
                    data=json.dumps(delivery.payload,ensure_ascii=False),vapid_private_key=str(key_file()),
                    vapid_claims={'sub':settings.PUSH_VAPID_SUBJECT},timeout=10,ttl=ttl)
            PushDelivery.objects.filter(pk=delivery.pk).update(status='sent',finished_at=timezone.now(),lease_until=None,error='')
            sent += 1
        except Exception as error:
            status = getattr(getattr(error,'response',None),'status_code',None)
            gone = status in (404,410)
            terminal = gone or delivery.attempts >= 5 or status in (400,401,403,413)
            if gone:
                PushDevice.objects.filter(pk=device.pk).update(active=False)
            PushDelivery.objects.filter(pk=delivery.pk).update(status='failed' if terminal else 'pending',
                error=f'Push service: HTTP {status}' if status else 'Push service temporarily unavailable',
                next_attempt=now+timedelta(seconds=min(1800,30*2**delivery.attempts)),lease_until=None,
                finished_at=now if terminal else None)
            failed += 1
    return sent,failed


def cleanup():
    now = timezone.now()
    PushDelivery.objects.filter(created_at__lt=now-timedelta(days=7)).delete()
    PushDevice.objects.filter(active=False,updated_at__lt=now-timedelta(days=90)).delete()
