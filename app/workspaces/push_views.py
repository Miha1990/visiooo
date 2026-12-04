import hashlib
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import FileResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from django.middleware.csrf import get_token
from django.contrib.staticfiles import finders
from cards.chat_views import api, payload, number
from cards.services import workspace_for, Conflict
from .models import Workspace, PushDevice
from .push import clean_subscription, public_key


@login_required
@never_cache
@require_GET
def settings_page(request):
    return render(request,'accounts/push_settings.html',{'workspace':workspace_for(request.user)})


@never_cache
@ensure_csrf_cookie
@require_GET
def config(request):
    if not request.user.is_authenticated:
        return JsonResponse({'error':'Войдите в аккаунт.'},status=401)
    workspace = workspace_for(request.user)
    options = {'visits':workspace.push_visits,'unique':workspace.push_unique,'booking':workspace.push_booking,'reminder':workspace.push_reminder}
    if workspace.chat_available:
        options['chat'] = workspace.push_chat
    return JsonResponse({'workspace':str(workspace.pk),'publicKey':public_key(),'preferences':options,
                         'version':workspace.push_version,'csrf':get_token(request),
                         'devices':list(PushDevice.objects.filter(workspace=workspace,active=True).values_list('endpoint_hash',flat=True))})


@login_required
@require_POST
@api
def preferences(request):
    workspace = workspace_for(request.user)
    body = payload(request)
    raw = body.get('preferences')
    if not isinstance(raw,dict):
        raise ValidationError('Выберите события для уведомлений.')
    with transaction.atomic():
        workspace = Workspace.objects.select_for_update().get(pk=workspace.pk)
        if number(body,'version') != workspace.push_version:
            raise Conflict('Настройки изменились в другой вкладке. Обновите страницу.')
        for kind in ('visits','unique','chat','booking','reminder'):
            if kind not in raw:
                continue
            if type(raw[kind]) is not bool:
                raise ValidationError('Проверьте галочки уведомлений.')
            if kind == 'chat' and raw[kind] and not workspace.chat_available:
                raise ValidationError('Эта опция пока недоступна аккаунту.')
            setattr(workspace,'push_'+kind,raw[kind])
        workspace.push_version += 1
        workspace.save(update_fields=['push_visits','push_unique','push_chat','push_booking','push_reminder','push_version'])
    return JsonResponse({'version':workspace.push_version})


@login_required
@require_POST
@api
def subscription(request):
    workspace = workspace_for(request.user)
    body = payload(request)
    operation = body.get('operation','subscribe')
    if operation in ('unsubscribe','test'):
        endpoint = body.get('endpoint')
        if not isinstance(endpoint,str) or len(endpoint)>2048:
            raise ValidationError('Не указано устройство.')
        devices = PushDevice.objects.filter(workspace=workspace,endpoint_hash=hashlib.sha256(endpoint.encode()).hexdigest())
        if operation == 'unsubscribe':
            devices.update(active=False)
        elif devices.filter(active=True).exists():
            import uuid
            # Only the requesting browser gets the explicit test notification.
            device = devices.get()
            from .models import PushDelivery
            PushDelivery.objects.create(workspace=workspace,device=device,kind='test',event_key='test:'+uuid.uuid4().hex,
                payload={'workspace':str(workspace.pk),'title':'Уведомления подключены','body':'Проверка уведомлений Visiooo.',
                         'url':'/app/push','tag':'push-test','kind':'test'})
        return JsonResponse({'ok':True})
    if operation != 'subscribe' or not public_key():
        raise ValidationError('Push-уведомления пока не настроены на сервере.')
    clean = clean_subscription(body.get('subscription'))
    with transaction.atomic():
        Workspace.objects.select_for_update().get(pk=workspace.pk)
        device = PushDevice.objects.select_for_update().filter(endpoint_hash=clean['endpoint_hash']).first()
        if device and (device.auth != clean['auth'] or device.p256dh != clean['p256dh']):
            raise ValidationError('Ключи подписки устройства изменились. Подключите устройство заново.')
        if (not device or not device.active or device.workspace_id != workspace.pk) and PushDevice.objects.filter(workspace=workspace,active=True).count() >= 20:
            raise ValidationError('Можно подключить до 20 устройств.')
        if device:
            for key, value in clean.items():
                setattr(device,key,value)
            device.workspace = workspace; device.active = True; device.save()
        else:
            PushDevice.objects.create(workspace=workspace,**clean)
    return JsonResponse({'ok':True})


@never_cache
@require_GET
def worker(request):
    response = FileResponse(open(finders.find('push-worker.js'),'rb'),content_type='application/javascript')
    response['Service-Worker-Allowed'] = '/app/'
    response['X-Content-Type-Options'] = 'nosniff'
    return response
