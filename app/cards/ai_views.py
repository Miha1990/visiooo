"""Owner controls. Destination/model selection always stays server-side."""
import uuid
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.http import Http404
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .ai_models import AccountAssistant, CardAIGoals, AIKnowledge, assistant_defaults
from .ai_assistant import validate_config, MODES, GOALS
from .ai_goals import GoalFormSet, GoalPolicyForm, card_goals, clean_goals
from .ai_provider import AIUnavailable, get_provider
from .chat_views import owned, locked_workspace, throttle
from .services import Conflict, own_card
from .models import Card


def version(value):
    try:
        return int(value)
    except (ValueError, TypeError):
        raise ValidationError('Обновите страницу: не указана версия настроек.')


@login_required
@never_cache
@require_http_methods(['GET', 'POST'])
def assistant(request):
    workspace = owned(request)
    record, _ = AccountAssistant.objects.get_or_create(workspace=workspace)
    config = record.config
    cards = Card.objects.filter(workspace=workspace, template__isnull=True).exclude(status='deleted').order_by('created_at', 'pk')
    card_id = request.POST.get('goal_card') if request.method == 'POST' and request.POST.get('operation') == 'goals' else request.GET.get('card')
    if card_id:
        try:
            card_id = uuid.UUID(card_id)
        except (ValueError, TypeError, AttributeError):
            raise Http404
    goal_card = get_object_or_404(cards, pk=card_id) if card_id else cards.first()
    policy = card_goals(goal_card, config)
    goals_bound = request.method == 'POST' and request.POST.get('operation') == 'goals'
    goal_formset = GoalFormSet(request.POST if goals_bound else None, initial=policy['goals'], prefix='goals')
    goal_policy = GoalPolicyForm(request.POST if goals_bound else None, initial=policy)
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
                    record = AccountAssistant.objects.select_for_update().get(pk=record.pk)
                    if version(request.POST.get('version')) != record.version:
                        raise Conflict('Настройки изменились. Обновите страницу.')
                    if operation == 'settings':
                        raw = {key: request.POST.get(key, '') for key in assistant_defaults()}
                        # Old clients may still send these fields; the new goals form is per-card.
                        for key in ('goal', 'custom_goal'):
                            raw[key] = request.POST.get(key, record.config.get(key, assistant_defaults()[key]))
                        raw.update(enabled=request.POST.get('enabled') == 'on',
                                   max_length=version(request.POST.get('max_length')))
                        config = validate_config(raw)
                        record.config = config
                    elif operation == 'goals':
                        if goal_card is None or not request.POST.get('goal_card'):
                            raise ValidationError('Выберите визитку для сохранения целей.')
                        goal_config = clean_goals(goal_formset, goal_policy)
                        CardAIGoals.objects.update_or_create(card=goal_card, defaults={'config': goal_config})
                    elif operation in ('knowledge', 'delete'):
                        entry_id = request.POST.get('entry_id')
                        entry = get_object_or_404(AIKnowledge, workspace=workspace, pk=entry_id) if entry_id else None
                        if operation == 'delete':
                            if entry is None:
                                raise ValidationError('Выберите запись базы знаний.')
                            entry.delete()
                        else:
                            if entry is None and AIKnowledge.objects.filter(workspace=workspace).count() >= 300:
                                raise ValidationError('До 300 записей знаний на аккаунт.')
                            kind, title, content = (request.POST.get(k, '').strip() for k in ('kind', 'title', 'content'))
                            if (kind not in ('faq','company','service') or not title or len(title) > 200
                                    or not content or len(content) > 4000 or '\x00' in title + content):
                                raise ValidationError('Заполните тип, заголовок (до 200) и содержание (до 4000 символов).')
                            entry = entry or AIKnowledge(workspace=workspace)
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
                    invalidate_jobs(workspace)
                target = reverse('ai_assistants')
                if operation == 'goals':
                    messages.success(request, 'Цели визитки сохранены.')
                    return redirect(f'{target}?card={goal_card.pk}#ai-goals')
                if operation == 'knowledge':
                    messages.success(request, 'Запись базы знаний сохранена. Отправьте вопрос в чате ещё раз, чтобы проверить ответ.')
                    return redirect(f'{target}?entry={entry.pk}#ai-knowledge')
                if operation == 'delete':
                    messages.success(request, 'Запись базы знаний удалена.')
                    return redirect(target + '#ai-knowledge')
                messages.success(request, 'Настройки ИИ-ассистента сохранены.')
                return redirect(target)
        except ValidationError as exc:
            error, status = ' '.join(exc.messages), 422
        except Conflict as exc:
            error, status = str(exc), 409
        except AIUnavailable:
            error, status = 'ИИ выключен, недоступен или занят. Проверьте конфигурацию сервера и повторите позже.', 503
    entries = AIKnowledge.objects.filter(workspace=workspace)
    return render(request, 'cards/ai_settings.html', {
        'workspace': workspace, 'config': config, 'version': record.version, 'entries': entries,
        'modes': MODES.items(), 'goals': GOALS.items(), 'error': error, 'notice': notice,
        'goal_cards': cards, 'goal_card': goal_card, 'goal_formset': goal_formset, 'goal_policy': goal_policy,
        'ai_enabled': settings.AI_ENABLED,
        'legacy_configs': record.legacy_configs,
        'selected_entry': request.GET.get('entry', ''),
        'enabled_entries_count': entries.filter(enabled=True).count(),
        'submitted': request.POST if request.method == 'POST' and status in (409,422) else None,
    }, status=status)


@login_required
@never_cache
@require_http_methods(['GET', 'POST'])
def legacy(request, pk):
    own_card(request.user, pk, allow_template=False)
    owned(request)
    response = redirect('ai_assistants')
    if request.method == 'POST':
        response.status_code = 307
    return response
