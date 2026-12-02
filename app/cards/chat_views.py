"""Card-scoped chat endpoints; the admin grant is checked on every request."""
import json
import secrets
import uuid
from functools import wraps
from io import BytesIO

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum, F
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .chatbot import chatbot_reply, message_text, validate_chatbot
from .chat_models import default_chatbot
from .models import Card, CardChatSettings, CardChatThread, CardChatMessage, CardChatImage
from .services import own_card, public_card, Conflict

COOKIE = 'visiooo_chat_visitor'


def api(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        try:
            return view(*args, **kwargs)
        except ValidationError as error:
            return JsonResponse({'error':' '.join(error.messages)}, status=422)
        except Conflict as error:
            return JsonResponse({'error':str(error)}, status=409)
    return never_cache(wrapped)


def payload(request):
    if len(request.body) > 1024 * 1024:
        raise ValidationError('Слишком много данных в запросе.')
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeDecodeError):
        raise ValidationError('Не удалось прочитать запрос.')
    if not isinstance(data, dict):
        raise ValidationError('Проверьте данные запроса.')
    return data


def owned(request, pk):
    card = own_card(request.user, pk, allow_template=False)
    if not card.chat_enabled:
        raise Http404
    return card


def available(request, public_id):
    card = public_card(public_id, workspace=getattr(request, 'domain_workspace', None), load_content=False)
    if not card.chat_enabled:
        raise Http404
    return card


def bot_for(card):
    record = CardChatSettings.objects.filter(card=card).first()
    return record.config if record else default_chatbot()


def visitor(request):
    token = request.COOKIES.get(COOKIE, '')
    if len(token) != 64 or any(c not in '0123456789abcdef' for c in token):
        token = secrets.token_hex(32)
    return token, salted_hmac('card-chat-visitor', token, algorithm='sha256').hexdigest()


def visitor_response(request, data, token):
    response = JsonResponse(data)
    response.set_cookie(COOKIE, token, max_age=90*86400, httponly=True,
                        secure=request.is_secure(), samesite='Lax')
    return response


def throttle(request, card):
    from config.middleware import cache_unavailable
    from redis.exceptions import RedisError
    # REMOTE_ADDR is the local proxy in production; X-Real-IP is overwritten by nginx.
    remote = request.META.get('HTTP_X_REAL_IP' if settings.TRUST_PROXY else 'REMOTE_ADDR', '')
    identity = salted_hmac('chat-rate', remote).hexdigest()
    try:
        for key, limit in [(f'chat-ip:{identity}',90), (f'chat-send:{card.pk}:{identity}',30)]:
            cache.add(key, 0, 60)
            try:
                count = cache.incr(key)
            except ValueError:
                count = 1
            if count > limit:
                response = JsonResponse({'error':'Слишком много сообщений. Повторите через минуту.'},status=429)
                response['Retry-After'] = '60'
                return response
    except RedisError:
        return cache_unavailable()


def number(data, key):
    value = data.get(key)
    if type(value) is not int or value < 0:
        raise ValidationError('Проверьте номер сообщения или версию настроек.')
    return value


def request_id(data):
    try:
        return uuid.UUID(str(data.get('requestId','')))
    except ValueError:
        raise ValidationError('Не указан идентификатор отправки. Обновите страницу.')


def append(thread, role, text, key=None):
    thread.last_seq += 1
    return CardChatMessage.objects.create(thread=thread,seq=thread.last_seq,role=role,text=text,request_id=key)


def thread_data(thread, *, owner=False, before=None):
    if not thread:
        return {'id':None,'status':'BOT','lastSeq':0,'messages':[],'hasOlder':False,'readThrough':0,'unreadCount':0}
    query = thread.messages.all()
    if before:
        query = query.filter(seq__lt=before)
    messages = list(query.order_by('-seq')[:101])
    older = len(messages) > 100
    messages = list(reversed(messages[:100]))
    unread = thread.messages.filter(role='VISITOR' if owner else 'OWNER',
                                   seq__gt=thread.owner_read if owner else thread.visitor_read).count()
    return {'id':str(thread.pk), 'name':thread.visitor_name or 'Посетитель', 'status':thread.status,
            'lastSeq':thread.last_seq,'readThrough':thread.visitor_read if owner else thread.owner_read,
            'unreadCount':unread, 'hasOlder':older,
            'messages':[{'id':str(m.pk),'seq':m.seq,'role':m.role,'text':m.text,'at':m.created_at.isoformat()} for m in messages]}


@login_required
@never_cache
@require_GET
def settings_page(request, pk):
    card = owned(request, pk)
    record, _ = CardChatSettings.objects.get_or_create(card=card)
    return render(request,'cards/chat_settings.html',{'card':card,'chat_config':record.config,'chat_version':record.version})


@login_required
@require_POST
@api
def settings_save(request, pk):
    card = owned(request, pk)
    data = payload(request)
    config = validate_chatbot(data.get('config'),card)
    with transaction.atomic():
        get_object_or_404(Card.objects.select_for_update(),pk=card.pk,chat_enabled=True)
        record, _ = CardChatSettings.objects.get_or_create(card=card)
        if record.version != number(data,'version'):
            raise Conflict('Настройки изменились в другой вкладке. Обновите страницу.')
        record.config, record.version = config, record.version+1
        record.save()
    return JsonResponse({'config':config,'version':record.version})


@login_required
@require_POST
@api
def preview(request, pk):
    card = owned(request, pk)
    data = payload(request)
    return JsonResponse(chatbot_reply(validate_chatbot(data.get('config'),card),data.get('message')))


@require_http_methods(['GET','POST'])
@ensure_csrf_cookie
@api
def public_chat(request, public_id):
    card = available(request,public_id)
    bot = bot_for(card)
    if not bot['enabled']:
        raise Http404
    token, identity = visitor(request)
    if request.method == 'GET':
        thread = CardChatThread.objects.filter(card=card,visitor_hash=identity).first()
        before = request.GET.get('before')
        if before is not None and (len(before) > 10 or not before.isdecimal() or not 0 < int(before) < 2**31):
            raise ValidationError('Проверьте номер сообщения.')
        data = thread_data(thread,before=int(before) if before else None)
    else:
        if request.COOKIES.get(COOKIE) != token:
            raise ValidationError('Разрешите cookie и откройте чат ещё раз.')
        limited = throttle(request,card)
        if limited is not None:
            return limited
        body = payload(request)
        text, key = message_text(body.get('message'),1000), request_id(body)
        name = body.get('name','')
        if not isinstance(name,str) or len(name) > 80:
            raise ValidationError('Имя — до 80 символов.')
        with transaction.atomic():
            # Serializes first-thread creation as well as messages for this card.
            get_object_or_404(Card.objects.select_for_update(),pk=card.pk,chat_enabled=True)
            bot = bot_for(card)
            if not bot['enabled']:
                raise Http404
            thread, _ = CardChatThread.objects.get_or_create(card=card,visitor_hash=identity)
            duplicate = thread.messages.filter(role='VISITOR',request_id=key).first()
            if duplicate and duplicate.text != text:
                raise Conflict('Этот идентификатор отправки уже использован для другого сообщения.')
            if not duplicate:
                if name.strip():
                    thread.visitor_name = name.strip()
                append(thread,'VISITOR',text,key)
                if thread.status != 'ACTIVE':
                    reply = chatbot_reply(bot,text)
                    append(thread,'BOT',reply['answer'])
                    thread.status = 'BOT' if reply['matched'] else 'WAITING'
                    thread.escalated |= not reply['matched']
                thread.save()
            data = thread_data(thread)
    data['bot'] = {key:bot[key] for key in ('title','welcome')}
    return visitor_response(request,data,token)


@require_POST
@api
def public_read(request, public_id):
    card = available(request,public_id)
    if not bot_for(card)['enabled']:
        raise Http404
    _, identity = visitor(request)
    data = payload(request)
    seq = number(data,'seq')
    with transaction.atomic():
        thread = CardChatThread.objects.select_for_update().filter(card=card,visitor_hash=identity).first()
        if thread:
            thread.visitor_read = max(thread.visitor_read,min(seq,thread.last_seq))
            thread.save(update_fields=['visitor_read'])
    return JsonResponse({'ok':True})


@login_required
@never_cache
@require_GET
def inbox(request, pk):
    return render(request,'cards/chat_inbox.html',{'card':owned(request,pk)})


@login_required
@require_GET
@api
def conversations(request, pk):
    card = owned(request,pk)
    threads = CardChatThread.objects.filter(card=card,escalated=True).order_by('-updated_at')
    status = request.GET.get('status')
    if status in ('WAITING','ACTIVE','CLOSED'):
        threads = threads.filter(status=status)
    # Bound list queries and expose only one-page message summaries.
    from django.core.paginator import Paginator
    from django.db.models import OuterRef, Subquery, Count, Q
    latest = CardChatMessage.objects.filter(thread_id=OuterRef('pk')).order_by('-seq').values('text')[:1]
    threads = threads.annotate(last_text=Subquery(latest),unread=Count('messages',filter=Q(
        messages__role='VISITOR',messages__seq__gt=F('owner_read'))))
    page = Paginator(threads,50).get_page(request.GET.get('page'))
    return JsonResponse({'threads':[{'id':str(t.pk),'name':t.visitor_name or 'Посетитель','status':t.status,
                                    'unreadCount':t.unread,'preview':(t.last_text or '')[:160],
                                    'at':t.updated_at.isoformat()} for t in page],
                         'page':page.number,'pages':page.paginator.num_pages,
                         'waiting':CardChatThread.objects.filter(card=card,status='WAITING').count()})


@login_required
@require_http_methods(['GET','POST'])
@api
def conversation(request, pk, thread_id):
    card = owned(request,pk)
    thread = get_object_or_404(CardChatThread,card=card,pk=thread_id,escalated=True)
    if request.method == 'GET':
        before = request.GET.get('before')
        if before is not None and (len(before) > 10 or not before.isdecimal() or not 0 < int(before) < 2**31):
            raise ValidationError('Проверьте номер сообщения.')
        return JsonResponse(thread_data(thread,owner=True,before=int(before) if before else None))
    body = payload(request)
    with transaction.atomic():
        get_object_or_404(Card.objects.select_for_update(),pk=card.pk,chat_enabled=True)
        thread = CardChatThread.objects.select_for_update().get(pk=thread.pk)
        operation = body.get('operation')
        if operation == 'reply':
            text, key = message_text(body.get('message')), request_id(body)
            duplicate = thread.messages.filter(role='OWNER',request_id=key).first()
            if duplicate and duplicate.text != text:
                raise Conflict('Идентификатор отправки уже использован.')
            if not duplicate:
                append(thread,'OWNER',text,key)
                thread.status = 'ACTIVE'
                thread.owner_read = thread.last_seq
        elif operation == 'close':
            if number(body,'expectedLastSeq') != thread.last_seq:
                raise Conflict('Пришло новое сообщение. Прочитайте его перед завершением.')
            thread.status = 'CLOSED'
            thread.owner_read = thread.last_seq
        elif operation == 'read':
            thread.owner_read = max(thread.owner_read,min(number(body,'seq'),thread.last_seq))
            thread.save(update_fields=['owner_read'])
            return JsonResponse(thread_data(thread,owner=True))
        else:
            raise ValidationError('Неизвестное действие с диалогом.')
        thread.save()
    return JsonResponse(thread_data(thread,owner=True))


@login_required
@require_POST
@api
def upload_image(request, pk):
    card = owned(request,pk)
    upload = request.FILES.get('file')
    if not upload:
        raise ValidationError('Выберите JPEG, PNG или WebP.')
    from .images import normalize_image
    from PIL import Image
    raw, _, _ = normalize_image(upload)
    with Image.open(BytesIO(raw)) as image:
        image.thumbnail((1600,1600))
        output = BytesIO()
        image.save(output,'WEBP',quality=85)
    data = output.getvalue()
    with transaction.atomic():
        # Images are bounded per card and retained for historical bot answers.
        get_object_or_404(Card.objects.select_for_update(),pk=card.pk,chat_enabled=True)
        images = CardChatImage.objects.filter(card=card)
        used = images.aggregate(total=Sum('bytes'))['total'] or 0
        if images.count() >= 300 or used + len(data) > 20*1024*1024:
            raise ValidationError('Достигнут лимит изображений чата: 300 файлов или 20 МБ.')
        image = CardChatImage.objects.create(card=card,image=data,bytes=len(data))
    return JsonResponse({'url':f'/chat-images/{image.pk}.webp'},status=201)


@require_GET
@never_cache
def image(request, image_id):
    image = get_object_or_404(CardChatImage.objects.select_related('card'),pk=image_id,card__chat_enabled=True)
    binding = getattr(request,'domain_workspace',None)
    if binding and image.card.workspace_id != binding.pk:
        raise Http404
    owner = request.user.is_authenticated and image.card.workspace.owner_id == request.user.pk
    if not owner:
        available(request,image.card.public_id)
        if not bot_for(image.card)['enabled']:
            raise Http404
    response = FileResponse(BytesIO(bytes(image.image)),content_type='image/webp')
    response['X-Content-Type-Options'] = 'nosniff'
    response['X-Robots-Tag'] = 'noindex, nofollow'
    return response
