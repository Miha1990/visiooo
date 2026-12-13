"""Account chat endpoints; the separate add-on entitlement is checked on every request."""
import json
import hashlib
import uuid
from functools import wraps
from io import BytesIO

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum, F
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .chatbot import chatbot_reply, message_text, validate_chatbot
from .chat_models import default_chatbot
from .chat_identity import COOKIE, MAX_AGE, visitor_identity, recovered_token, recovery_credential, max_or_csrf, max_visitor_token
from .models import Card, CardChatSettings, CardChatThread, CardChatMessage, CardChatImage
from .services import own_card, public_card, workspace_for, Conflict
from workspaces.models import Workspace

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


def owned(request):
    workspace = workspace_for(request.user)
    if not workspace.chat_available:
        raise Http404
    return workspace


def locked_workspace(workspace):
    workspace = get_object_or_404(Workspace.objects.select_for_update(),pk=workspace.pk)
    if not workspace.chat_available:
        raise Http404
    return workspace


def available(request, public_id):
    card = public_card(public_id, workspace=getattr(request, 'domain_workspace', None), load_content=False)
    if not card.workspace.chat_available:
        raise Http404
    return card


def bot_for(workspace):
    record = CardChatSettings.objects.filter(workspace=workspace).first()
    return record.config if record else default_chatbot()


def visitor(request, workspace=None):
    return visitor_identity(request, workspace)


def visitor_response(request, data, token, workspace):
    response = JsonResponse({**data, 'visitorRecoveryToken': recovery_credential(request, workspace, token)})
    response.set_cookie(COOKIE, token, max_age=MAX_AGE, httponly=True,
                        secure=request.is_secure(), samesite='Lax')
    return response


def throttle(request, workspace):
    from config.middleware import cache_unavailable
    from redis.exceptions import RedisError
    # REMOTE_ADDR is the local proxy in production; X-Real-IP is overwritten by nginx.
    remote = request.META.get('HTTP_X_REAL_IP' if settings.TRUST_PROXY else 'REMOTE_ADDR', '')
    identity = salted_hmac('chat-rate', remote).hexdigest()
    try:
        for key, limit in [(f'chat-ip:{identity}',90), (f'chat-send:{workspace.pk}:{identity}',30)]:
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
    return CardChatMessage.objects.create(thread=thread,seq=thread.last_seq,role=role,text=text,request_id=key,
                                         source_card_id=thread.card_id)


def thread_data(thread, *, owner=False, before=None):
    if not thread:
        return {'id':None,'status':'BOT','lastSeq':0,'messages':[],'hasOlder':False,'readThrough':0,'unreadCount':0,'needsReply':False}
    query = thread.messages.all()
    if before:
        query = query.filter(seq__lt=before)
    messages = list(query.order_by('-seq')[:101])
    older = len(messages) > 100
    messages = list(reversed(messages[:100]))
    unread = thread.messages.filter(role='VISITOR' if owner else 'OWNER',
                                   seq__gt=thread.owner_read if owner else thread.visitor_read).count()
    last_role=next((m.role for m in reversed(messages) if m.role!='BOT'),None)
    if thread.escalated and thread.status!='CLOSED' and (before or last_role is None):
        last_role=thread.messages.exclude(role='BOT').order_by('-seq').values_list('role',flat=True).first()
    jobs = ai_jobs(thread)
    suggestion = next((job for job in jobs if job.status == 'suggested'), None) if owner else None
    return {'id':str(thread.pk), 'name':thread.visitor_name or 'Посетитель', 'status':thread.status,
            'aiPending': any(job.status in ('pending','running') for job in jobs),
            **({'aiSuggestion': suggestion.answer if suggestion else ''} if owner else {}),
            'lastSeq':thread.last_seq,'readThrough':thread.visitor_read if owner else thread.owner_read,
            'needsReply':thread.escalated and thread.status!='CLOSED' and (thread.status=='WAITING' or last_role=='VISITOR'),
            'unreadCount':unread, 'hasOlder':older,
            'messages':[{'id':str(m.pk),'seq':m.seq,'role':m.role,'text':m.text,'at':m.created_at.isoformat()} for m in messages]}


def ai_jobs(thread):
    if not hasattr(thread, '_ai_jobs'):
        from .ai_models import AIJob
        thread._ai_jobs = list(AIJob.objects.filter(message__thread=thread, message__seq=thread.last_seq))
    return thread._ai_jobs


def polled_thread_data(request, thread, *, owner=False, before=None, bot=None):
    # Permission, publication and add-on checks happen before this comparison.
    # Include read positions and bot greeting, so receipts/settings never go stale.
    ai_state = [(job.status, job.updated_at.isoformat()) for job in ai_jobs(thread)] if thread else []
    state = [owner, str(thread.pk) if thread else None, ai_state,
             [thread.last_seq, thread.owner_read, thread.visitor_read, thread.status,
              thread.visitor_name, thread.updated_at.isoformat()] if thread else None,
             [bot['title'], bot['welcome']] if bot else None]
    token = hashlib.sha256(json.dumps(state,ensure_ascii=False).encode()).hexdigest()
    if before is None and request.GET.get('pollToken') == token:
        return {'unchanged':True,'pollToken':token}
    return {**thread_data(thread,owner=owner,before=before),'pollToken':token}


@login_required
@never_cache
@require_GET
def settings_page(request):
    workspace = owned(request)
    record, _ = CardChatSettings.objects.get_or_create(workspace=workspace)
    return render(request,'cards/chat_settings.html',{'workspace':workspace,'chat_config':record.config,'chat_version':record.version,'legacy_chat_configs':record.legacy_configs})


@login_required
@require_POST
@api
def settings_save(request):
    workspace = owned(request)
    data = payload(request)
    config = validate_chatbot(data.get('config'),workspace)
    with transaction.atomic():
        locked_workspace(workspace)
        record, _ = CardChatSettings.objects.get_or_create(workspace=workspace)
        if record.version != number(data,'version'):
            raise Conflict('Настройки изменились в другой вкладке. Обновите страницу.')
        record.config, record.version = config, record.version+1
        record.save()
    return JsonResponse({'config':config,'version':record.version})


@login_required
@require_POST
@api
def preview(request):
    workspace = owned(request)
    limited = throttle(request,workspace)
    if limited is not None:
        return limited
    data = payload(request)
    return JsonResponse(chatbot_reply(validate_chatbot(data.get('config'),workspace),data.get('message'),allow_ai=False))


@max_or_csrf
@require_http_methods(['GET','POST'])
@ensure_csrf_cookie
@api
def public_chat(request, public_id):
    card = available(request,public_id)
    workspace = card.workspace
    bot = bot_for(workspace)
    from .ai_assistant import active_config
    assistant = active_config(workspace)
    if assistant:
        bot = {**bot, 'title': assistant.config['name'], 'welcome': assistant.config['welcome']}
    if not bot['enabled']:
        raise Http404
    token, identity = visitor(request, workspace)
    if request.method == 'GET':
        thread = CardChatThread.objects.filter(workspace=workspace,visitor_hash=identity).first()
        before = request.GET.get('before')
        if before is not None and (len(before) > 10 or not before.isdecimal() or not 0 < int(before) < 2**31):
            raise ValidationError('Проверьте номер сообщения.')
        data = polled_thread_data(request,thread,before=int(before) if before else None,bot=bot)
    else:
        if (request.COOKIES.get(COOKIE) != token and recovered_token(request, workspace) != token
                and max_visitor_token(request) != token):
            raise ValidationError('Разрешите cookie и откройте чат ещё раз.')
        limited = throttle(request,workspace)
        if limited is not None:
            return limited
        body = payload(request)
        text, key = message_text(body.get('message'),1000), request_id(body)
        name = body.get('name','')
        if not isinstance(name,str) or len(name) > 80:
            raise ValidationError('Имя — до 80 символов.')
        with transaction.atomic():
            # Serialize thread creation and sends across every card of the account.
            locked_workspace(workspace)
            available(request,public_id)
            bot = bot_for(workspace)
            assistant = active_config(workspace)
            if assistant:
                bot = {**bot, 'title': assistant.config['name'], 'welcome': assistant.config['welcome']}
            if not bot['enabled']:
                raise Http404
            thread, _ = CardChatThread.objects.get_or_create(workspace=workspace,visitor_hash=identity,defaults={'card':card})
            duplicate = thread.messages.filter(role='VISITOR',request_id=key).first()
            if duplicate and duplicate.text != text:
                raise Conflict('Этот идентификатор отправки уже использован для другого сообщения.')
            if not duplicate:
                thread.card = card
                if name.strip():
                    thread.visitor_name = name.strip()
                message = append(thread,'VISITOR',text,key)
                from workspaces.push import chat_event
                chat_event(workspace,message)
                # Local keyword rules always take precedence, including ACTIVE.
                # They never contact Ollama or depend on the AI server switch.
                # Keep the owner conversation active after a prepared reply.
                reply = chatbot_reply(bot, text, allow_ai=False)
                if reply and reply['matched']:
                    from .ai_models import AIJob
                    AIJob.objects.filter(message__thread=thread,
                        status__in=['pending', 'running', 'suggested']).update(status='cancelled')
                    append(thread, 'BOT', reply['answer'])
                    if thread.status == 'ACTIVE':
                        thread.handoff_notified = True
                    elif thread.status == 'WAITING' or thread.handoff_notified:
                        thread.status, thread.handoff_notified = 'WAITING', True
                    else:
                        thread.status = 'BOT'
                elif thread.status in ('BOT', 'CLOSED') and not thread.handoff_notified:
                    queued = False
                    if assistant and settings.AI_ENABLED:
                        from .ai_worker import enqueue
                        queued = enqueue(message, assistant)
                    if queued:
                        manual = assistant.config['mode'] == 'manual'
                        thread.status = 'WAITING' if manual else 'BOT'
                        thread.escalated |= manual
                        thread.handoff_notified = manual
                    else:
                        answer = assistant.config['unavailable'] if assistant else bot['fallback']
                        append(thread, 'BOT', answer)
                        thread.status, thread.handoff_notified, thread.escalated = 'WAITING', True, True
                else:
                    # The owner may still need to join; AI can help with unknown
                    # messages in WAITING when both server/account switches are on.
                    # ACTIVE remains a live owner conversation (manual suggestions only).
                    thread.handoff_notified = True
                    if thread.status != 'ACTIVE':
                        thread.status = 'WAITING'
                    if (assistant and settings.AI_ENABLED and
                            (thread.status == 'WAITING' or assistant.config['mode'] == 'manual')):
                        from .ai_worker import enqueue
                        if not enqueue(message, assistant) and assistant.config['mode'] != 'manual':
                            append(thread, 'BOT', assistant.config['unavailable'])
                thread.save()
            data = thread_data(thread)
    if not data.get('unchanged'):
        data['bot'] = {key:bot[key] for key in ('title','welcome')}
    return visitor_response(request,data,token,workspace)


@max_or_csrf
@require_POST
@api
def public_read(request, public_id):
    card = available(request,public_id)
    workspace = card.workspace
    if not bot_for(workspace)['enabled']:
        raise Http404
    _, identity = visitor(request, workspace)
    data = payload(request)
    seq = number(data,'seq')
    with transaction.atomic():
        thread = CardChatThread.objects.select_for_update().filter(workspace=workspace,visitor_hash=identity).first()
        if thread:
            thread.visitor_read = max(thread.visitor_read,min(seq,thread.last_seq))
            thread.save(update_fields=['visitor_read'])
    return JsonResponse({'ok':True})


@login_required
@never_cache
@require_GET
def inbox(request):
    return render(request,'cards/chat_inbox.html',{'workspace':owned(request)})


@login_required
@never_cache
@require_GET
@api
def conversations(request):
    workspace = owned(request)
    threads = CardChatThread.objects.filter(workspace=workspace,escalated=True).order_by('-updated_at')
    from django.db.models import OuterRef, Subquery, Count, Q
    from django.db.models.functions import Coalesce
    messages=CardChatMessage.objects.filter(thread_id=OuterRef('pk'))
    # Indexed per-thread lookups avoid grouping the entire historical message table.
    latest_visitor=messages.filter(role='VISITOR').order_by('-seq').values('seq')[:1]
    latest_owner=messages.filter(role='OWNER').order_by('-seq').values('seq')[:1]
    threads=threads.annotate(last_visitor=Coalesce(Subquery(latest_visitor),0),
        last_owner=Coalesce(Subquery(latest_owner),0))
    # Count conversations once, even when they are both unread and unanswered.
    attention = threads.exclude(status='CLOSED').filter(Q(status='WAITING') | Q(last_visitor__gt=F('owner_read')) | Q(last_visitor__gt=F('last_owner'))).count()
    unread_count=CardChatMessage.objects.filter(thread__workspace=workspace,thread__escalated=True,
        role='VISITOR',seq__gt=F('thread__owner_read')).exclude(thread__status='CLOSED').count()
    unanswered=threads.exclude(status='CLOSED').filter(Q(status='WAITING') | Q(last_visitor__gt=F('last_owner')))
    counts={'waiting':threads.filter(status='WAITING').count(),'attentionCount':attention,'unreadCount':unread_count,'unansweredCount':unanswered.count()}
    if request.GET.get('summary') == '1':
        return JsonResponse(counts)
    status = request.GET.get('status')
    if status in ('WAITING','ACTIVE','CLOSED'):
        threads = threads.filter(status=status)
    # Bound list queries and expose only one-page message summaries.
    from django.core.paginator import Paginator
    latest = messages.order_by('-seq').values('text')[:1]
    unread=messages.filter(role='VISITOR',seq__gt=OuterRef('owner_read')).order_by().values('thread_id').annotate(total=Count('pk')).values('total')
    threads = threads.annotate(last_text=Subquery(latest),unread=Coalesce(Subquery(unread),0))
    if status == 'UNREAD':
        threads=threads.exclude(status='CLOSED').filter(unread__gt=0)
    elif status == 'UNANSWERED':
        threads=threads.exclude(status='CLOSED').filter(Q(status='WAITING') | Q(last_visitor__gt=F('last_owner')))
    page = Paginator(threads,50).get_page(request.GET.get('page'))
    return JsonResponse({'threads':[{'id':str(t.pk),'name':t.visitor_name or 'Посетитель','status':t.status,
                                    'unreadCount':t.unread if t.status!='CLOSED' else 0,
                                    'needsReply':t.status!='CLOSED' and (t.status=='WAITING' or t.last_visitor>t.last_owner),
                                    'preview':(t.last_text or '')[:160],
                                    'at':t.updated_at.isoformat()} for t in page],
                         'page':page.number,'pages':page.paginator.num_pages,
                         **counts})


@login_required
@require_http_methods(['GET','POST'])
@api
def conversation(request, thread_id):
    workspace = owned(request)
    thread = get_object_or_404(CardChatThread,workspace=workspace,pk=thread_id,escalated=True)
    if request.method == 'GET':
        before = request.GET.get('before')
        if before is not None and (len(before) > 10 or not before.isdecimal() or not 0 < int(before) < 2**31):
            raise ValidationError('Проверьте номер сообщения.')
        return JsonResponse(polled_thread_data(request,thread,owner=True,before=int(before) if before else None))
    body = payload(request)
    with transaction.atomic():
        locked_workspace(workspace)
        thread = CardChatThread.objects.select_for_update().get(pk=thread.pk)
        operation = body.get('operation')
        if operation == 'reply':
            text, key = message_text(body.get('message')), request_id(body)
            duplicate = thread.messages.filter(role='OWNER',request_id=key).first()
            if duplicate and duplicate.text != text:
                raise Conflict('Идентификатор отправки уже использован.')
            if not duplicate:
                from .ai_models import AIJob
                AIJob.objects.filter(message__thread=thread, status__in=['pending','running','suggested']).update(status='cancelled')
                append(thread,'OWNER',text,key)
                thread.status = 'ACTIVE'
                thread.handoff_notified = True
                thread.owner_read = thread.last_seq
        elif operation == 'close':
            if number(body,'expectedLastSeq') != thread.last_seq:
                raise Conflict('Пришло новое сообщение. Прочитайте его перед завершением.')
            thread.status = 'CLOSED'
            from .ai_models import AIJob
            AIJob.objects.filter(message__thread=thread, status__in=['pending','running','suggested']).update(status='cancelled')
            thread.handoff_notified = False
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
def upload_image(request):
    workspace = owned(request)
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
        # Images are bounded per account and retained for historical bot answers.
        locked_workspace(workspace)
        images = CardChatImage.objects.filter(workspace=workspace)
        used = images.aggregate(total=Sum('bytes'))['total'] or 0
        if images.count() >= 300 or used + len(data) > 20*1024*1024:
            raise ValidationError('Достигнут лимит изображений чата: 300 файлов или 20 МБ.')
        image = CardChatImage.objects.create(workspace=workspace,image=data,bytes=len(data))
    return JsonResponse({'url':f'/chat-images/{image.pk}.webp'},status=201)


@require_GET
@never_cache
def image(request, image_id):
    image = get_object_or_404(CardChatImage.objects.select_related('workspace__owner'),pk=image_id)
    workspace = image.workspace
    if not workspace.chat_available:
        raise Http404
    binding = getattr(request,'domain_workspace',None)
    if binding and workspace.pk != binding.pk:
        raise Http404
    owner = request.user.is_authenticated and workspace.owner_id == request.user.pk
    if not owner:
        card_id = Card.objects.filter(workspace=workspace,status='published',blocked=False,
            template__isnull=True,published_revision__isnull=False).values_list('public_id',flat=True).first()
        if not card_id:
            raise Http404
        available(request,card_id)
        if not bot_for(workspace)['enabled']:
            raise Http404
    response = FileResponse(BytesIO(bytes(image.image)),content_type='image/webp')
    response['X-Content-Type-Options'] = 'nosniff'
    response['X-Robots-Tag'] = 'noindex, nofollow'
    return response


@login_required
@never_cache
@require_http_methods(['GET','POST'])
def legacy(request, pk, destination, thread_id=None):
    from django.urls import reverse
    own_card(request.user,pk,allow_template=False)
    owned(request)
    response = HttpResponse(status=307 if request.method == 'POST' else 302)
    response['Location'] = reverse(destination,kwargs={'thread_id':thread_id} if thread_id else None)
    return response
