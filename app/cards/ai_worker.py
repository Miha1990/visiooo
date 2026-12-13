"""Durable AI jobs; lease fencing and rechecks prevent stale replies in the shared chat."""
from datetime import timedelta
import uuid
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import Q, F
from django.utils import timezone

from .ai_models import AIJob, AIRequestControl, AccountAssistant
from .ai_provider import AIBusy
from .ai_assistant import answer_question
from .models import CardChatThread


@transaction.atomic
def enqueue(message, assistant):
    control, _ = AIRequestControl.objects.get_or_create(pk=1)
    AIRequestControl.objects.select_for_update().get(pk=control.pk)
    AIJob.objects.filter(message__thread=message.thread, status__in=['pending', 'running']).update(status='cancelled')
    if AIJob.objects.filter(status__in=['pending', 'running']).count() >= 100:
        return False
    AIJob.objects.get_or_create(message=message, defaults={
        'card_id': message.source_card_id or message.thread.card_id,
        'workspace_id': assistant.workspace_id, 'config_version': assistant.version})
    return True


def invalidate_jobs(workspace):
    """Called under the workspace lock when settings/knowledge change."""
    from .chat_views import append
    jobs = AIJob.objects.filter(workspace=workspace, status__in=['pending','running','suggested']).select_related('message')
    for job in jobs:
        thread = CardChatThread.objects.select_for_update().get(pk=job.message.thread_id)
        if (thread.last_seq == job.message.seq and thread.status == 'BOT'
                and not thread.handoff_notified):
            from .chat_views import bot_for
            append(thread, 'BOT', bot_for(workspace)['fallback'])
            thread.status, thread.escalated, thread.handoff_notified = 'WAITING', True, True
            thread.save()
        job.status = 'cancelled'
        job.save(update_fields=['status', 'updated_at'])


def process_one():
    try:
        return _process_one()
    except ObjectDoesNotExist:
        # A card/account/thread can be deleted while generation is in flight.
        return True


def _process_one():
    now = timezone.now()
    with transaction.atomic():
        control, _ = AIRequestControl.objects.get_or_create(pk=1)
        AIRequestControl.objects.select_for_update().get(pk=control.pk)
        job = AIJob.objects.select_for_update().filter(
            Q(status='pending') | Q(status='running', lease_until__lt=now)).order_by('created_at').first()
        if not job:
            return False
        job.status, job.lease_token = 'running', uuid.uuid4()
        job.lease_until = now + timedelta(seconds=3 * settings.AI_REQUEST_TIMEOUT + 45)
        job.attempts += 1
        job.save()
    job = AIJob.objects.select_related('workspace__owner', 'card', 'message__thread').get(pk=job.pk)
    config_record = AccountAssistant.objects.filter(workspace=job.workspace).first()
    thread = job.message.thread
    def eligible(record, thread):
        return (record and record.version == job.config_version and record.config.get('enabled')
                and record.config.get('mode') != 'off' and job.workspace.chat_available
                and job.workspace.owner.is_active and job.card is not None
                and job.card.workspace_id == job.workspace_id == thread.workspace_id
                and job.card.status == 'published' and not job.card.blocked
                and thread.last_seq == job.message.seq and thread.card_id == job.card_id
                and (thread.status == 'BOT' and not thread.handoff_notified
                     or thread.status == 'WAITING'
                     or record.config['mode'] == 'manual' and thread.status == 'ACTIVE'))
    from .services import active_subscription
    from .chat_views import bot_for
    if (not eligible(config_record, thread) or not active_subscription(job.workspace)
            or not bot_for(job.workspace)['enabled']):
        AIJob.objects.filter(pk=job.pk, lease_token=job.lease_token, status='running').update(status='cancelled')
        return True
    config = config_record.config
    history_query = thread.messages.filter(seq__lt=job.message.seq)
    from .ai_knowledge_access import restricted_history
    if restricted_history(job.workspace):
        # Old answers may contain facts that were since made private or scoped to another card.
        history_query = history_query.filter(source_card_id=job.card_id, role='VISITOR')
    history = list(reversed(list(history_query.order_by('-seq').values('role', 'text')[:6])))
    try:
        if not settings.AI_ENABLED:
            # A job can have been queued immediately before the server switch
            # was turned off. Complete it locally, without contacting Ollama.
            answer, matched, source = bot_for(job.workspace)['fallback'], False, 'disabled'
        elif job.attempts > 2 or job.created_at < now - timedelta(minutes=5):
            answer, matched, source = config['unavailable'], False, 'expired'
        else:
            answer, matched, source = answer_question(job.workspace, config, job.message.text, history, card=job.card)
    except AIBusy:
        AIJob.objects.filter(pk=job.pk, lease_token=job.lease_token, status='running').update(
            status='pending', attempts=F('attempts') - 1, updated_at=timezone.now())
        return False
    with transaction.atomic():
        # Match the chat's lock order (workspace -> thread -> job).
        from .chat_views import append, bot_for
        from .services import active_subscription
        from workspaces.models import Workspace
        workspace = Workspace.objects.select_for_update().get(pk=job.workspace_id)
        thread = CardChatThread.objects.select_for_update().get(pk=thread.pk)
        current = AIJob.objects.select_for_update().get(pk=job.pk)
        record = AccountAssistant.objects.filter(workspace=workspace).first()
        job.card.refresh_from_db()
        if (current.status != 'running' or current.lease_token != job.lease_token):
            return True
        if (not workspace.chat_available or not workspace.owner.is_active or not eligible(record, thread) or not active_subscription(workspace)
                or not bot_for(workspace)['enabled']):
            current.status = 'cancelled'
        elif config['mode'] == 'manual':
            current.status, current.answer, current.source = 'suggested', answer, source
        else:
            append(thread, 'BOT', answer)
            if not matched:
                thread.status, thread.escalated, thread.handoff_notified = 'WAITING', True, True
            thread.save()
            current.status, current.source = 'done', source
        current.save()
    return True
