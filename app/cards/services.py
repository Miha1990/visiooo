from copy import deepcopy

from django.core.exceptions import ValidationError
from django.db import transaction, IntegrityError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from billing.models import Subscription
from workspaces.models import Workspace
from .models import Card, CardRevision, CardAddress
from .validation import validate_content
from .asset_cleanup import schedule_cleanup


class Conflict(Exception):
    pass


def workspace_for(user):
    return get_object_or_404(Workspace, owner=user, membership__user=user, membership__role='owner')


def own_card(user, pk, *, allow_template=True):
    from django.db.models import Q
    scope = Q(workspace__owner=user, workspace__membership__user=user, workspace__membership__role='owner', template__isnull=True)
    if allow_template and user.is_staff and user.has_perm('cards.change_cardtemplate'):
        scope |= Q(template__isnull=False)
    card = get_object_or_404(Card.objects.select_related('published_revision', 'template', 'workspace'), scope,
                             pk=pk, status__in=['draft', 'published'])
    if card.template_id and not (user.is_staff and user.has_perm('cards.change_cardtemplate')):
        from django.http import Http404
        raise Http404
    return card


def active_subscription(workspace):
    sub = Subscription.objects.filter(workspace=workspace).first()
    return bool(sub and sub.is_active)


@transaction.atomic
def create_card(user):
    workspace = Workspace.objects.select_for_update().get(pk=workspace_for(user).pk)
    limit = 3 if active_subscription(workspace) else 1
    if workspace.card_set.filter(template__isnull=True).exclude(status='deleted').count() >= limit:
        raise ValidationError(f'Доступно визиток: {limit}. Для трёх визиток нужен активный Профи.')
    card = Card.objects.create(workspace=workspace)
    CardAddress.objects.create(card=card, address=card.public_id)
    return card


@transaction.atomic
def duplicate_card(user, pk):
    Workspace.objects.select_for_update().get(pk=workspace_for(user).pk)
    source = own_card(user, pk, allow_template=False)
    content = deepcopy(source.draft)
    validate_content(content, workspace=source.workspace)
    card = create_card(user)
    # Files belong to the same workspace and remain referenced by both cards.
    # The new card gets its own URL and publication history.
    card.draft = content
    card.blocked = source.blocked
    card.save(update_fields=['draft', 'blocked'])
    return card


@transaction.atomic
def save_card(user, pk, version, content, address=None, address_confirmed=False):
    card = own_card(user, pk)
    if card.template_id:
        from .template_cards import editor_content
        content = editor_content(content)
    Workspace.objects.select_for_update().get(pk=card.workspace_id)
    if card.draft_version != version:
        raise Conflict('Визитка изменена в другой вкладке. Обновите страницу.')
    changes = {}
    if address is not None and address != card.public_id:
        from .addresses import clean_address
        address = clean_address(address, card)
        if not address_confirmed:
            raise ValidationError('Подтвердите смену ссылки: QR-код изменится, старая ссылка перестанет открывать визитку.')
        try:
            with transaction.atomic():
                CardAddress.objects.get_or_create(address=card.public_id, defaults={'card':card})
                reservation, _ = CardAddress.objects.get_or_create(address=address, defaults={'card':card})
                if reservation.card_id != card.pk:
                    raise ValidationError('Этот адрес уже занят. Выберите другой.')
        except IntegrityError:
            raise ValidationError('Этот адрес уже занят. Выберите другой.')
        changes['public_id'] = address
    validate_content(content, workspace=card.workspace)
    from .blocks import validate_gallery_limit
    validate_gallery_limit(content, card.draft)
    # Conditional UPDATE also protects against stale writes with SQLite.
    changed = Card.objects.filter(pk=card.pk, draft_version=version, status__in=['draft', 'published']).update(
        draft=content, draft_version=version + 1, updated_at=timezone.now(), **changes)
    if not changed:
        raise Conflict('Визитка изменена в другой вкладке. Скопируйте правки и обновите страницу.')
    schedule_cleanup(card.workspace_id)


@transaction.atomic
def publish_card(user, pk, version, publication_conditions=''):
    workspace = Workspace.objects.select_for_update().get(pk=workspace_for(user).pk)
    card = get_object_or_404(Card.objects.select_for_update(), pk=pk, workspace=workspace,
                            status__in=['draft', 'published'])
    if card.template_id:
        raise ValidationError('Эта визитка предназначена для шаблонов. Используйте «Отправить в шаблоны».')
    if card.draft_version != version:
        raise Conflict('Перед публикацией обновите страницу: черновик уже изменён.')
    if card.blocked:
        raise ValidationError('Визитка заблокирована администратором.')
    if not user.email_verified_at:
        raise ValidationError('Сначала подтвердите email по ссылке из письма.')
    if not active_subscription(workspace):
        raise ValidationError('Для публикации необходим оплаченный Профи.')
    validate_content(card.draft, workspace=workspace, allow_empty_buttons=False)
    revision = CardRevision.objects.create(card=card, content=card.draft,
                                            publication_conditions=publication_conditions)
    card.published_revision = revision
    card.status = 'published'
    card.save(update_fields=['published_revision', 'status', 'updated_at'])
    schedule_cleanup(workspace.pk)
    return card


@transaction.atomic
def delete_card(user, pk):
    workspace = Workspace.objects.select_for_update().get(pk=workspace_for(user).pk)
    card = own_card(user, pk, allow_template=False)
    # Keep the identifier reserved for existing printed QR codes.
    Card.objects.filter(pk=card.pk).update(status='deleted', draft={}, published_revision=None)
    card.revisions.all().delete()
    schedule_cleanup(workspace.pk)


@transaction.atomic
def unpublish_card(user, pk):
    Workspace.objects.select_for_update().get(pk=workspace_for(user).pk)
    card = own_card(user, pk, allow_template=False)
    Card.objects.filter(pk=card.pk).update(status='draft')


def public_card(public_id, workspace=None, *, load_content=True):
    from django.db.models import Exists, OuterRef, Q
    from billing.models import AccessGrant
    now = timezone.now()
    grants = AccessGrant.objects.filter(workspace_id=OuterRef('workspace_id'), revoked_at__isnull=True,
        starts_at__lte=now).filter(Q(permanent=True) | Q(ends_at__gt=now))
    scope = {'workspace': workspace} if workspace is not None else {}
    cards = Card.objects.select_related('published_revision', 'workspace').defer('draft').alias(
        has_access_grant=Exists(grants)).filter(workspace__owner__is_active=True,
        workspace__subscription__isnull=False).filter(
        Q(workspace__subscription__status='active', workspace__subscription__paid_until__gt=now) |
        Q(has_access_grant=True))
    if not load_content:
        cards = cards.defer('published_revision__content')
    return get_object_or_404(cards, public_id=public_id, template__isnull=True, status='published', blocked=False,
                            published_revision__isnull=False, **scope)
