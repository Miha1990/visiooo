"""Owner-only actions for the existing assistant's knowledge tab."""
import json
import uuid

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Count, Case, When, Value
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from .ai_models import AccountAssistant, AIKnowledge, AIKnowledgeTraining
from .ai_knowledge import KnowledgeForm, reset_index, mark_duplicate, DuplicateIndex, import_forms, entry_json, MAX_APPROVED, MAX_PENDING
from .chat_views import locked_workspace, owned
from .services import Conflict

OPERATIONS = {'knowledge', 'delete', 'approve', 'reject', 'merge', 'bulk', 'analyze_text', 'import_json', 'training_stop', 'training_retry'}


def training_tasks(workspace):
    return AIKnowledgeTraining.objects.filter(workspace=workspace).annotate(
        queue_order=Case(When(status__in=['queued', 'running'], then=Value(0)), default=Value(1))
    ).order_by('queue_order', '-created_at')


def owned_entry(workspace, value):
    try:
        value = uuid.UUID(str(value))
    except (ValueError, TypeError):
        raise Http404
    return get_object_or_404(AIKnowledge, workspace=workspace, pk=value)


def changed(record):
    record.version += 1
    record.save(update_fields=['version', 'updated_at'])
    from .ai_worker import invalidate_jobs
    invalidate_jobs(record.workspace)


def check_quota(workspace, additional):
    if AIKnowledge.objects.filter(workspace=workspace, status='approved').count() + additional > MAX_APPROVED:
        raise ValidationError('До 300 утверждённых записей на аккаунт. Удалите или отклоните лишние записи.')


def knowledge_action(request, workspace):
    forms = import_forms(request.FILES.get('json_file'), workspace) if request.POST['operation'] == 'import_json' else None
    return _knowledge_action(request, workspace, forms)


@transaction.atomic
def _knowledge_action(request, workspace, imported_forms=None):
    from .ai_views import version
    locked_workspace(workspace)
    record = AccountAssistant.objects.select_for_update().get(workspace=workspace)
    if version(request.POST.get('version')) != record.version:
        raise Conflict('Настройки изменились. Обновите страницу перед сохранением.')
    op = request.POST['operation']
    base = reverse('ai_assistants')
    target = ('?' + request.GET.urlencode() if request.GET else '') + '#ai-knowledge'
    client_changed = False
    if op in ('knowledge', 'delete', 'approve', 'reject', 'merge'):
        entry = owned_entry(workspace, request.POST['entry_id']) if request.POST.get('entry_id') else None
        if entry and request.POST.get('entry_version') and version(request.POST['entry_version']) != entry.version:
            raise Conflict('Запись изменена. Обновите страницу и проверьте новую версию.')
        if op == 'knowledge':
            form = KnowledgeForm(request.POST, workspace=workspace, instance=entry or AIKnowledge(workspace=workspace))
            if not form.is_valid():
                raise ValidationError('Заполните тип, название и ответ. Проверьте поля записи ниже.')
            if entry is None:
                check_quota(workspace, 1)
            entry = form.save(commit=False)
            mark_duplicate(entry)
            reset_index(entry)
            entry.save()
            form.save_m2m()
            client_changed = entry.status == 'approved'
            target = f'?entry={entry.pk}#ai-knowledge'
            messages.success(request, 'Запись базы знаний сохранена. Отправьте вопрос в чате ещё раз, чтобы проверить ответ.'
                             if client_changed else 'Предложение сохранено. Для использования в чате подтвердите его.')
        elif entry is None:
            raise ValidationError('Выберите запись базы знаний.')
        elif op == 'delete':
            client_changed = entry.status == 'approved'
            entry.delete()
            messages.success(request, 'Запись базы знаний удалена.')
        elif op == 'approve':
            if entry.status != 'pending' or request.POST.get('reviewed') != 'on':
                raise ValidationError('Откройте предложение и подтвердите проверку источника и предупреждений.')
            check_quota(workspace, 1)
            entry.status = 'approved'
            entry.enabled = entry.publish_enabled
            reset_index(entry)
            entry.save()
            client_changed = True
            messages.success(request, 'Запись утверждена и поставлена в очередь индексации.'
                             if entry.enabled and entry.visibility in ('public', 'direct')
                             else 'Запись утверждена. Выключенные и закрытые записи не индексируются для клиентского поиска.')
        elif op == 'reject':
            client_changed = entry.status == 'approved'
            entry.status, entry.enabled = 'rejected', False
            reset_index(entry)
            entry.save()
            messages.success(request, 'Запись отклонена.')
        elif op == 'merge':
            other = owned_entry(workspace, request.POST.get('merge_target'))
            if entry.status != 'pending' or other.status != 'approved' or other.pk == entry.pk or request.POST.get('reviewed') != 'on':
                raise ValidationError('Выберите утверждённую запись и подтвердите проверку объединённого ответа.')
            policy_fields = ('visibility', 'scope_all', 'link_policy', 'contact_policy', 'material_policy', 'is_paid_material')
            if (any(getattr(entry, key) != getattr(other, key) for key in policy_fields)
                    or not entry.scope_all and set(entry.assigned_cards.values_list('pk', flat=True)) != set(other.assigned_cards.values_list('pk', flat=True))):
                raise ValidationError('Для объединения сначала задайте одинаковые доступность, правила выдачи и визитки обеих записей.')
            content = request.POST.get('merged_content', '').strip()
            if not content or len(content) > 4000 or '\x00' in content:
                raise ValidationError('Проверьте объединённый ответ (до 4000 символов).')
            other.content = content
            other.alternatives = list(dict.fromkeys(other.alternatives + entry.alternatives + [entry.question or entry.title]))[:10]
            other.source = (other.source + '\n' + entry.source).strip()[:500]
            reset_index(other)
            other.save()
            entry.status, entry.enabled, entry.duplicate_of = 'rejected', False, other
            reset_index(entry)
            entry.save()
            client_changed = True
            messages.success(request, 'Утверждённая запись обновлена. Предложение сохранено как отклонённое, исходные данные не потеряны.')
    elif op == 'analyze_text':
        from .ai_training import split_text
        from .ai_provider import get_provider
        get_provider()  # Validate the server switch/provider without making a network request in the web process.
        if AIKnowledgeTraining.objects.filter(workspace=workspace, status__in=['queued', 'running']).count() >= 3:
            raise ValidationError('Уже выполняются три задачи. Дождитесь окончания или остановите одну.')
        chunks = split_text(request.POST.get('training_text', ''))
        task = AIKnowledgeTraining.objects.create(workspace=workspace, source='Текст владельца', chunks=chunks)
        target = f'?training={task.pk}#ai-knowledge'
        messages.success(request, 'Текст поставлен в очередь анализа. Предложения появятся ниже и потребуют подтверждения.')
    elif op == 'import_json':
        forms = imported_forms
        if AIKnowledge.objects.filter(workspace=workspace, status='pending').count() + len(forms) > MAX_PENDING:
            raise ValidationError('До 600 ожидающих подтверждения предложений. Сначала разберите текущую очередь.')
        task = AIKnowledgeTraining.objects.create(workspace=workspace, source='Импорт JSON', chunks=[], status='done')
        duplicates = DuplicateIndex(workspace)
        for form in forms:
            entry = form.save(commit=False)
            entry.workspace, entry.training, entry.status = workspace, task, 'pending'
            mark_duplicate(entry, duplicates)
            entry.save()
            form.save_m2m()
            duplicates.add(entry)
        target = f'?training={task.pk}&status=pending#ai-knowledge'
        messages.success(request, f'Предпросмотр импорта: {len(forms)} записей. Существующая база не изменена; подтвердите нужные предложения.')
    elif op in ('training_stop', 'training_retry'):
        try:
            pk = uuid.UUID(request.POST.get('training_id', ''))
        except ValueError:
            raise Http404
        task = get_object_or_404(AIKnowledgeTraining, workspace=workspace, pk=pk)
        if op == 'training_stop' and task.status in ('queued', 'running'):
            task.status, task.lease_token = 'stopped', None
        elif op == 'training_retry' and task.status in ('stopped', 'failed') and task.cursor < len(task.chunks):
            task.status, task.attempts, task.retry_at, task.error = 'queued', 0, None, ''
        else:
            raise ValidationError('Задача уже завершена или её состояние изменилось.')
        task.save()
        target = f'?training={task.pk}#ai-knowledge'
        messages.success(request, 'Состояние обработки обновлено. Промежуточные предложения сохранены.')
    elif op == 'bulk':
        action = request.POST.get('bulk_action')
        try:
            token = request.POST.get('all_snapshot') if action == 'approve_all' else None
            snapshot = signing.loads(token or request.POST.get('snapshot', ''), salt=f'knowledge:{workspace.pk}', max_age=3600)
        except signing.BadSignature:
            raise Conflict('Список устарел. Обновите страницу.')
        versions = {pk: ver for pk, ver in snapshot}
        keys = list(versions) if action == 'approve_all' else list(dict.fromkeys(request.POST.getlist('selected')))
        if not keys or len(keys) > (MAX_PENDING if action == 'approve_all' else 25) or any(key not in versions for key in keys):
            raise ValidationError('Выберите записи на текущей странице.')
        entries = list(AIKnowledge.objects.filter(workspace=workspace, pk__in=keys))
        if len(entries) != len(keys) or any(entry.version != versions[str(entry.pk)] for entry in entries):
            raise Conflict('Записи изменились. Обновите страницу и проверьте их ещё раз.')
        if action in ('approve_all', 'approve_selected'):
            entries = [e for e in entries if e.status == 'pending' and not e.duplicate_of_id and not e.analysis.get('conflicts')]
            check_quota(workspace, len(entries))
        elif action not in ('enable', 'disable', 'delete', 'reject', 'reindex'):
            raise ValidationError('Выберите массовое действие.')
        for entry in entries:
            client_changed |= entry.status == 'approved'
            if action == 'delete':
                entry.delete()
                continue
            if action.startswith('approve'):
                entry.status = 'approved'
                entry.enabled = entry.publish_enabled
                client_changed = True
            elif action == 'enable':
                entry.publish_enabled = True
                entry.enabled = entry.status == 'approved'
            elif action == 'disable':
                entry.publish_enabled, entry.enabled = False, False
            elif action == 'reject':
                entry.status, entry.enabled = 'rejected', False
            reset_index(entry)
            entry.save()
        messages.success(request, f'Обработано записей: {len(entries)}. Дубли и предложения с противоречиями требуют отдельной проверки перед подтверждением.')
    if client_changed:
        changed(record)
    return redirect(base + target)


def knowledge_context(request, workspace, record):
    all_entries = AIKnowledge.objects.filter(workspace=workspace)
    active = all_entries.filter(status='approved', enabled=True)
    approved = active.filter(visibility__in=['public', 'direct'])
    indexed = approved.filter(indexed_at__isnull=False, embedding_model=settings.AI_EMBEDDING_MODEL, index_error='')
    errors = approved.exclude(index_error='')
    stats = dict(total=all_entries.count(), active=active.count(), indexed=indexed.count(),
                 waiting=approved.count() - indexed.count() - errors.count(), errors=errors.count(),
                 pending=all_entries.filter(status='pending').count(), duplicates=all_entries.exclude(status='rejected').filter(duplicate_of__isnull=False).count())
    entries = all_entries.select_related('duplicate_of').prefetch_related('assigned_cards')
    query = request.GET.get('q', '')[:200].strip()
    if query:
        entries = entries.filter(Q(title__icontains=query) | Q(question__icontains=query) | Q(content__icontains=query) | Q(category__icontains=query))
    category, status = request.GET.get('category', ''), request.GET.get('status', '')
    if category:
        entries = entries.filter(category=category[:100])
    if status in ('pending', 'approved', 'rejected'):
        entries = entries.filter(status=status)
    training = request.GET.get('training', '')
    if training:
        try:
            entries = entries.filter(training_id=uuid.UUID(training))
        except ValueError:
            raise Http404
    selected = request.GET.get('entry', '')
    page_number = request.GET.get('page')
    if selected and not page_number:
        # A saved record should be visible even when its alphabetic position is on another page.
        page_ids = list(entries.values_list('pk', flat=True))
        page_number = next((i // 25 + 1 for i, pk in enumerate(page_ids) if str(pk) == selected), 1)
    page = Paginator(entries, 25).get_page(page_number)
    all_pending = [(str(pk), ver) for pk, ver in entries.filter(status='pending').values_list('pk', 'version')]
    rows = []
    for entry in page:
        bound = request.method == 'POST' and request.POST.get('operation') == 'knowledge' and request.POST.get('entry_id') == str(entry.pk)
        form = KnowledgeForm(request.POST if bound else None, workspace=workspace, instance=entry, auto_id=f'entry_{entry.pk}_%s')
        if bound:
            form.is_valid()
        rows.append((entry, form))
    bound_new = request.method == 'POST' and request.POST.get('operation') == 'knowledge' and not request.POST.get('entry_id')
    add_form = KnowledgeForm(request.POST if bound_new else None, workspace=workspace, instance=AIKnowledge(workspace=workspace), auto_id='new_%s')
    if bound_new:
        add_form.is_valid()
    params = request.GET.copy()
    params.pop('page', None)
    return dict(entries=page.object_list, knowledge_rows=rows, knowledge_page=page, knowledge_stats=stats,
                enabled_entries_count=stats['active'], knowledge_add_form=add_form,
                knowledge_categories=all_entries.exclude(category='').values_list('category', flat=True).distinct().order_by('category'),
                knowledge_q=query, knowledge_category=category, knowledge_status=status, knowledge_training=training,
                knowledge_embedding_model=settings.AI_EMBEDDING_MODEL,
                knowledge_page_query=params.urlencode(),
                knowledge_snapshot=signing.dumps([(str(e.pk), e.version) for e in page], salt=f'knowledge:{workspace.pk}'),
                knowledge_all_snapshot=signing.dumps(all_pending, salt=f'knowledge:{workspace.pk}', compress=True),
                knowledge_pending_filtered=len(all_pending),
                knowledge_tasks=training_tasks(workspace)[:10],
                merge_targets=all_entries.filter(status='approved').only('pk', 'title', 'content'),
                training_text=request.POST.get('training_text', '') if request.method == 'POST' else '')


@login_required
@never_cache
@require_GET
def export(request):
    workspace = owned(request)
    entries = AIKnowledge.objects.filter(workspace=workspace).prefetch_related('assigned_cards')
    if request.GET.get('all') != '1':
        entries = entries.filter(status='approved')
    data = {'schema_version': 1, 'exported_at': timezone.now().isoformat(), 'entries': [entry_json(e) for e in entries]}
    response = HttpResponse(json.dumps(data, ensure_ascii=False, indent=2), content_type='application/json; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="visiooo-knowledge.json"'
    return response


@login_required
@never_cache
@require_GET
def progress(request):
    workspace = owned(request)
    tasks = training_tasks(workspace).annotate(proposed=Count('proposals'))[:10]
    return JsonResponse({'tasks': [{'id': str(t.pk), 'status': t.status, 'label': t.get_status_display(),
                                   'cursor': t.cursor, 'total': len(t.chunks), 'progress': t.progress,
                                   'proposed': t.proposed, 'error': t.error} for t in tasks]})
