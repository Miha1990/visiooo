"""Owner controls. Destination/model selection always stays server-side."""
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_GET

from .ai_models import CardAssistant, AIKnowledge, assistant_defaults
from .ai_assistant import validate_config, MODES, GOALS
from .ai_provider import AIUnavailable, get_provider
from .chat_views import owned, locked_workspace, throttle
from .services import Conflict


@login_required
@never_cache
@require_GET
def index(request):
    workspace = owned(request)
    cards = workspace.card_set.filter(template__isnull=True).exclude(status='deleted')
    return render(request, 'cards/ai_index.html', {'cards': cards})


def version(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        raise ValidationError('Обновите страницу: не указана версия настроек.')


@login_required
@never_cache
@require_http_methods(['GET', 'POST'])
def assistant(request, pk):
    workspace = owned(request)
    card = get_object_or_404(workspace.card_set, pk=pk, template__isnull=True)
    if card.status == 'deleted':
        raise Http404
    record, _ = CardAssistant.objects.get_or_create(card=card)
    config = record.config
    error, notice, status = '', '', 200
    if request.method == 'POST':
        try:
            operation = request.POST.get('operation')
            if operation == 'check':
                limited = throttle(request, workspace)
                if limited is not None:
                    return limited
                provider = get_provider()
                health = provider.health_check()
                loaded = provider.get_model_status()
                notice = (f"API доступен. Чат-модель: {'найдена' if health['chat_model'] else 'не найдена'}. "
                          f"Эмбеддинги: {'найдены' if health['embedding_model'] else 'не найдены'}. "
                          f"Загружено моделей: {len(loaded)}.")
            else:
                with transaction.atomic():
                    locked_workspace(workspace)
                    record = CardAssistant.objects.select_for_update().get(pk=record.pk)
                    if version(request.POST.get('version')) != record.version:
                        raise Conflict('Настройки изменились. Обновите страницу.')
                    if operation == 'settings':
                        raw = {key: request.POST.get(key, '') for key in assistant_defaults()}
                        raw.update(enabled=request.POST.get('enabled') == 'on',
                                   max_length=version(request.POST.get('max_length')))
                        config = validate_config(raw)
                        record.config = config
                    elif operation in ('knowledge', 'delete'):
                        entry_id = request.POST.get('entry_id')
                        entry = get_object_or_404(AIKnowledge, card=card, pk=entry_id) if entry_id else None
                        if operation == 'delete':
                            if entry is None:
                                raise ValidationError('Выберите запись базы знаний.')
                            entry.delete()
                        else:
                            if entry is None and AIKnowledge.objects.filter(card=card).count() >= 100:
                                raise ValidationError('До 100 записей знаний на визитку.')
                            kind, title, content = (request.POST.get(k, '').strip() for k in ('kind', 'title', 'content'))
                            if (kind not in ('faq','company','service') or not title or len(title) > 200
                                    or not content or len(content) > 4000 or '\x00' in title + content):
                                raise ValidationError('Заполните тип, заголовок (до 200) и содержание (до 4000 символов).')
                            entry = entry or AIKnowledge(card=card)
                            entry.kind, entry.title, entry.content = kind, title, content
                            entry.enabled = request.POST.get('entry_enabled') == 'on'
                            entry.version += 1
                            entry.embedding, entry.embedding_model, entry.indexed_at = [], '', None
                            entry.save()
                    else:
                        raise ValidationError('Неизвестное действие.')
                    record.version += 1
                    record.save()
                    from .ai_worker import invalidate_jobs
                    invalidate_jobs(card)
                target = reverse('ai_assistant', kwargs={'pk': card.pk})
                return redirect(target + ('#ai-knowledge' if operation in ('knowledge', 'delete') else ''))
        except ValidationError as exc:
            error, status = ' '.join(exc.messages), 422
        except Conflict as exc:
            error, status = str(exc), 409
        except AIUnavailable:
            error, status = 'ИИ выключен, недоступен или занят. Проверьте конфигурацию сервера и повторите позже.', 503
    entries = AIKnowledge.objects.filter(card=card)
    return render(request, 'cards/ai_settings.html', {
        'card': card, 'config': config, 'version': record.version, 'entries': entries,
        'modes': MODES.items(), 'goals': GOALS.items(), 'error': error, 'notice': notice,
        'ai_enabled': settings.AI_ENABLED,
        'submitted': request.POST if request.method == 'POST' and status in (409,422) else None,
    }, status=status)
