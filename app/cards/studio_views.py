from copy import deepcopy
from uuid import UUID
from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe
from accounts.views import redirect303
from .models import CardTemplate, TemplateIcon
from .designs import BLOCKS, DEFAULT, from_content, validate_design, validate_resources, icon_ids
from .studio_forms import TemplateForm, NewTemplateForm, IconForm
from .examples import get_example
from .services import own_card, save_card, create_card, Conflict


def manager(view):
    @wraps(view)
    @staff_member_required(login_url='/accounts/login')
    def wrapped(request, *args, **kwargs):
        if not request.user.has_perm('cards.change_cardtemplate'):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return never_cache(wrapped)


def demo(design, preset_id=None):
    from .premium import PREMIUM_ID, demo as premium_demo
    if str(preset_id) == PREMIUM_ID:
        return premium_demo(design)
    from .builtin_templates import EXAMPLE_TEMPLATES
    slug = next((slug for slug, entry in EXAMPLE_TEMPLATES.items() if entry[0] == str(preset_id)), 'designer')
    example = get_example(slug)
    content = deepcopy(example['content'])
    content.update(design=deepcopy(design), accent=design['accent'], phone='+79990000000')
    return {'content': content, 'example_assets': example['assets'],
            'example_qr_url': example['qr_url'], 'example_vcard_url': example['vcard_url']}


@manager
@require_http_methods(['GET','POST'])
def create(request):
    if not request.user.has_perm('cards.add_cardtemplate'):
        raise PermissionDenied
    form = NewTemplateForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        from .template_cards import start_editor
        with transaction.atomic():
            item = form.save(commit=False)
            item.draft = deepcopy(DEFAULT)
            item.save()
            card = start_editor(request.user, item)
        return redirect303(f'/app/cards/{card.pk}/edit')
    return render(request, 'studio/create.html', {'form': form},
                  status=422 if request.method == 'POST' else 200)


@manager
@require_http_methods(['GET','POST'])
def index(request):
    if request.method == 'POST':
        if not request.user.has_perm('cards.add_cardtemplate'):
            raise PermissionDenied
        from .template_cards import start_editor
        with transaction.atomic():
            item = CardTemplate.objects.create(name='Новый шаблон', draft=deepcopy(DEFAULT))
            card = start_editor(request.user, item)
        return redirect303(f'/app/cards/{card.pk}/edit')
    return render(request, 'studio/index.html', {'items': CardTemplate.objects.all()})


@manager
@require_http_methods(['GET','POST'])
def edit(request, pk):
    item = get_object_or_404(CardTemplate, pk=pk)
    if hasattr(item, 'editing_card'):
        return redirect303(f'/app/cards/{item.editing_card.pk}/edit')
    if request.method == 'GET':
        return render(request, 'studio/open_editor.html', {'item':item})
    form = TemplateForm(request.POST if request.method == 'POST' else None, item=item)
    status = 200
    if request.method == 'POST':
        status = 422
        if form.is_valid():
            try:
                validate_resources(form.design, request.user)
                from .blocks import validate_gallery_limit
                validate_gallery_limit({'design':form.design}, {'design':item.draft})
            except ValidationError as error:
                form.add_error(None,error)
        if not form.errors:
            with transaction.atomic():
                locked = CardTemplate.objects.select_for_update().get(pk=pk)
                if locked.version != form.cleaned_data['version']:
                    form.add_error(None, 'Шаблон изменён в другой вкладке. Обновите страницу перед сохранением.')
                    status = 409
                else:
                    for field in ('name','description','category','position'):
                        setattr(locked, field, form.cleaned_data[field])
                    locked.draft = form.design
                    locked.version += 1
                    if request.POST.get('operation') == 'publish':
                        # Explicit publication promotes the author's own icons to
                        # immutable shared copies; customer-private icons stay private.
                        for custom in TemplateIcon.objects.filter(pk__in=icon_ids(form.design),owner=request.user):
                            shared=TemplateIcon.objects.create(name=custom.name,svg=custom.svg)
                            for role, value in locked.draft.get('icons',{}).items():
                                if value == str(custom.pk): locked.draft['icons'][role]=str(shared.pk)
                            for settings in locked.draft.get('blockStyles',{}).values():
                                if settings.get('icon') == str(custom.pk): settings['icon']=str(shared.pk)
                        locked.published = deepcopy(form.design)
                        locked.published_version += 1
                        locked.status = 'published'
                    locked.save()
                    if request.headers.get('Accept') == 'application/json':
                        return JsonResponse({'version':locked.version,'design':locked.draft,
                            'published':request.POST.get('operation') == 'publish',
                            'icons':[{'id':str(icon.pk),'name':icon.name} for icon in TemplateIcon.objects.filter(pk__in=icon_ids(locked.draft))]})
                    messages.success(request, 'Визитка отправлена в шаблоны и доступна пользователям.' if request.POST.get('operation') == 'publish' else 'Черновик шаблона сохранён.')
                    return redirect303(f'/control/templates/{pk}')
        if request.headers.get('Accept') == 'application/json':
            return JsonResponse({'error':' '.join(str(error) for errors in form.errors.values() for error in errors)},status=status)
    design = form.design if hasattr(form, 'design') else (item.draft or deepcopy(DEFAULT))
    context = {'item': item, 'form': form, **demo(design, item.pk),
               'blocks': [{'key': key, 'label': dict(BLOCKS)[key]} for key in design['blocks']]}
    from .visual_views import editor_context
    context.update(editor_context(context['content'],request.user,template=True,example_pdf_url=context.get('example_pdf_url','')))
    return render(request, 'studio/edit.html', context, status=status)


@manager
@require_POST
def archive(request, pk):
    with transaction.atomic():
        item = get_object_or_404(CardTemplate.objects.select_for_update(), pk=pk)
        try:
            version = int(request.POST.get('version','0'))
        except ValueError:
            version = 0
        if item.version != version:
            return HttpResponse('Шаблон изменён. Обновите страницу.', status=409)
        item.status = 'archived'
        item.version += 1
        item.save()
    messages.success(request, 'Шаблон убран из каталога. Визитки клиентов сохранят своё оформление.')
    return redirect303('/control/templates')


@manager
@require_POST
def from_card(request, pk):
    if not request.user.has_perm('cards.add_cardtemplate'):
        raise PermissionDenied
    card = own_card(request.user, pk)
    definition = from_content(card.draft)
    for field in ('sourceId','sourceVersion','sourceName'):
        definition.pop(field, None)
    item = CardTemplate.objects.create(name='Оформление моей визитки', draft=definition)
    messages.success(request, 'Скопировано только оформление. Контакты, личные фотографии и ссылки в шаблон не переносятся.')
    return redirect303(f'/control/templates/{item.pk}')


@manager
@require_http_methods(['GET','POST'])
def icons(request):
    form = IconForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        if not request.user.has_perm('cards.add_templateicon'):
            raise PermissionDenied
        TemplateIcon.objects.create(name=form.cleaned_data['name'], svg=form.cleaned_data['image'])
        messages.success(request, 'Значок добавлен. Теперь его можно выбрать в настройках шаблона.')
        return redirect303('/control/icons')
    return render(request, 'studio/icons.html', {'form': form, 'icons': TemplateIcon.objects.all()},
                  status=422 if request.method == 'POST' else 200)


@require_safe
def icon(request, pk):
    item = get_object_or_404(TemplateIcon, pk=pk)
    from .visual_views import can_read_icon
    if not can_read_icon(request,item):
        from django.http import Http404
        raise Http404
    response = HttpResponse(item.svg, content_type='image/svg+xml')
    response['Content-Security-Policy'] = "default-src 'none'; sandbox"
    response['Cache-Control'] = 'private, no-store' if item.owner_id else 'public, max-age=86400, immutable'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


def template_content(item, content, *, complete=False):
    definition = deepcopy(validate_design(item.published))
    if not complete:
        original = from_content(content)
        definition['blocks'] = deepcopy(original['blocks'])
        media = {'avatar': content.get('avatarAssetId'), 'cover': content.get('headerAssetId'),
                 'carousel': content.get('galleryAssetIds'), 'video': content.get('videos') or content.get('video'),
                 'document': content.get('document'), 'map': content.get('map')}
        for role, value in media.items():
            if value and role not in definition['blocks']:
                definition['blocks'].append(role)
        definition['hidden'] = [key for key in original.get('hidden', []) if key in definition['blocks']]
        definition['images'] = deepcopy(original.get('images', {}))
        if definition.get('carousel') or original.get('carousel'):
            definition['carousel'] = {**deepcopy(original.get('carousel', {})), **definition.get('carousel', {}),
                                      'photos': deepcopy(original.get('carousel', {}).get('photos', []))}
        for key in ('caption', 'saveLabel', 'phoneLabel', 'emailLabel', 'socialLabel'):
            definition[key] = original.get(key, DEFAULT[key])
        if not content.get('design'):
            definition['caption'] = ''
        # A sample's absolute canvas must not hide or overlap existing content.
        if definition.get('canvas'):
            definition['canvas']['enabled'] = False
    definition.update(sourceId=str(item.pk), sourceVersion=item.published_version, sourceName=item.name)
    content = deepcopy(content)
    content.update(design=definition, accent=definition['accent'])
    if complete:
        content.pop('layout', None)
    else:
        from .template_theme import apply_theme
        content = apply_theme(content, item.published_content or {})
    return content


@manager
@require_POST
def flexible(request, pk):
    from .template_cards import start_editor
    item = get_object_or_404(CardTemplate, pk=pk)
    card = start_editor(request.user, item)
    return redirect303(f'/app/cards/{card.pk}/edit')


@manager
@require_POST
def send(request, pk):
    from .template_cards import send_to_catalog
    card = own_card(request.user, pk)
    if not card.template_id:
        from django.http import Http404
        raise Http404
    form = NewTemplateForm(request.POST)
    if not form.is_valid():
        return HttpResponse(form.errors.as_text(), status=422)
    try:
        if request.POST.get('shared_media') != 'yes':
            raise ValidationError('Подтвердите, что изображения и иконки можно использовать в шаблонах.')
        send_to_catalog(request.user, pk, int(request.POST.get('draft_version', '0')), form.cleaned_data)
    except Conflict as error:
        return HttpResponse(str(error), status=409)
    except (ValueError, ValidationError) as error:
        return HttpResponse(' '.join(error.messages) if isinstance(error, ValidationError) else 'Проверьте версию черновика.', status=422)
    messages.success(request, 'Визитка отправлена в шаблоны. Пользователи могут выбрать её оформление.')
    return redirect303(f'/app/cards/{pk}/edit')


@never_cache
@require_safe
def asset(request, pk, asset_id, *, icon=False):
    from .models import Asset, ButtonIconAsset
    from .image_slots import content_asset_ids
    from .button_icons import all_buttons
    from .asset_views import document_response
    from .icon_views import asset_response
    from django.http import Http404
    item = get_object_or_404(CardTemplate, pk=pk, status='published')
    if not hasattr(item, 'editing_card'):
        raise Http404
    content = item.published_content
    refs = ({str(b.get('icon', {}).get('customAssetId')) for b in all_buttons(content)}
            if icon else content_asset_ids(content))
    if str(asset_id) not in refs:
        raise Http404
    resource = get_object_or_404(ButtonIconAsset if icon else Asset, pk=asset_id, workspace=item.editing_card.workspace)
    response = asset_response(resource, True) if icon else document_response(request, resource)
    response['Cache-Control'] = 'private, no-store'
    return response


@login_required
@never_cache
@require_http_methods(['GET','POST'])
def catalog(request, pk=None):
    card = own_card(request.user, pk) if pk else None
    if request.method == 'POST':
        try:
            template_id = UUID(request.POST.get('template_id', ''))
        except (ValueError, TypeError):
            from django.http import Http404
            raise Http404
        item = get_object_or_404(CardTemplate, pk=template_id, status='published')
        saved_keys = []
        try:
            with transaction.atomic():
                target = card if card else create_card(request.user)
                content = template_content(item, target.draft, complete=card is None and bool(item.published_content))
                if item.published_content:
                    from .template_cards import customer_content
                    content = customer_content(item, content, target.workspace, saved_keys, complete=card is None)
                version = int(request.POST.get('draft_version', '0')) if card else target.draft_version
                save_card(request.user, target.pk, version, content)
        except (ValueError, ValidationError, Conflict) as error:
            from .images import private_storage
            for key in saved_keys:
                private_storage().delete(key)
            messages.error(request, ' '.join(error.messages) if isinstance(error, ValidationError) else 'Черновик изменён. Обновите страницу и повторите выбор.')
        except Exception:
            from .images import private_storage
            for key in saved_keys:
                private_storage().delete(key)
            raise
        else:
            messages.success(request, 'Шаблон применён. Добавьте свои данные и опубликуйте визитку.')
            return redirect303(f'/app/cards/{target.pk}/edit')
        return redirect303(f'/app/cards/{pk}/edit' if card else '/app/templates')
    return catalog_page(request, card)


def template_entry(item):
    if not item.published_content:
        return {'item': item, **demo(item.published, item.pk)}
    content = deepcopy(item.published_content)
    from .image_slots import IMAGE_FIELDS
    for slot, field in IMAGE_FIELDS.items():
        if content.get('design', {}).get('images', {}).get(slot):
            content.pop(field, None)
    if content.get('design', {}).get('carousel', {}).get('photos'):
        content.pop('galleryAssetIds', None)
    return {'item': item, 'content': content, 'template_preview': item}


@require_safe
def public_catalog(request):
    return catalog_page(request)


@require_safe
def template_detail(request, pk):
    item = get_object_or_404(CardTemplate, pk=pk, status='published')
    card = None
    if request.GET.get('card') and request.user.is_authenticated:
        try:
            card_id = UUID(request.GET['card'])
        except ValueError:
            from django.http import Http404
            raise Http404
        card = own_card(request.user, card_id)
    return render(request, 'studio/template_detail.html', {'item': item, 'card': card})


@require_safe
def template_preview(request, pk):
    item = get_object_or_404(CardTemplate, pk=pk, status='published')
    response = render(request, 'cards/public.html', {**template_entry(item), 'catalog_preview': True})
    response['X-Frame-Options'] = 'SAMEORIGIN'
    return response


def catalog_page(request, card=None):
    from .catalog_navigation import category_navigation
    selected_category = request.GET.get('category', '').strip()
    templates = CardTemplate.objects.filter(status='published').defer('draft').order_by('position','name','pk')
    if selected_category:
        templates = templates.filter(category=selected_category)
    from django.core.paginator import Paginator
    from urllib.parse import urlencode
    page=Paginator(templates,6).get_page(request.GET.get('page'))
    page_url=lambda number: '?'+urlencode({'category':selected_category,'page':number})
    items = [template_entry(item) for item in page]
    from django.urls import reverse
    url = reverse('template_catalog', args=[card.pk]) if card else reverse('public_templates') if request.path == '/templates' else reverse('template_catalog_create')
    return render(request, 'studio/catalog.html', {'items': items, 'card': card,'catalog_page':page,
                  'previous_page_url':page_url(page.previous_page_number()) if page.has_previous() else '',
                  'next_page_url':page_url(page.next_page_number()) if page.has_next() else '',
                  'template_categories': category_navigation(url, selected_category),
                  'selected_category': selected_category})
