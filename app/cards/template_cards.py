"""Template authors use the customer editor; catalog entries remain snapshots."""
from copy import deepcopy
import uuid

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction

from .models import Asset, ButtonIconAsset, Card, CardTemplate, TemplatePhoto, empty_content
from .services import Conflict


def editor_content(content):
    """Template authors can add media even when the original design omitted it."""
    content = deepcopy(content)
    if content.get('design'):
        from .designs import editor_design
        design = editor_design(content['design'])
        design['hidden'] = [key for key in design['hidden'] if key not in ('carousel','video','document','map')]
        content['design'] = design
    return content


@transaction.atomic
def start_editor(user, item):
    from workspaces.models import Workspace, Membership
    from billing.models import Subscription
    from .designs import BLOCKS, DEFAULT
    item = CardTemplate.objects.select_for_update().get(pk=item.pk)
    existing = Card.objects.filter(template=item).first()
    if existing:
        return existing
    workspace, _ = Workspace.objects.get_or_create(owner=user)
    Membership.objects.get_or_create(user=user, workspace=workspace)
    Subscription.objects.get_or_create(workspace=workspace)
    content = empty_content()
    # Preserve existing catalog designs when opening their flexible editor.
    content.update(design=deepcopy(item.draft), accent=item.draft['accent'])
    if not item.published_version and item.version == 1 and item.draft == DEFAULT:
        content['design']['blocks'] = [key for key, _ in BLOCKS]
    return Card.objects.create(template=item, workspace=workspace, draft=content)


@transaction.atomic
def send_to_catalog(user, pk, version, metadata):
    from .services import own_card
    from .validation import validate_content
    from .designs import BLOCKS, from_content, validate_resources
    from .image_slots import IMAGE_FIELDS
    card = own_card(user, pk)
    card = Card.objects.select_for_update().get(pk=card.pk)
    if not card.template_id:
        raise ValidationError('Это обычная визитка.')
    item = CardTemplate.objects.select_for_update().get(pk=card.template_id)
    if card.draft_version != version:
        raise Conflict('Черновик изменился. Сохраните визитку и повторите отправку.')
    content = deepcopy(card.draft)
    validate_content(content, workspace=card.workspace)
    definition = from_content(content)
    if not content.get('design'):
        definition['blocks'] = [key for key, _ in BLOCKS]
    validate_resources(definition, card.workspace.owner)
    from .models import TemplateIcon
    from .designs import icon_ids
    for custom in TemplateIcon.objects.filter(pk__in=icon_ids(definition), owner__isnull=False):
        shared = TemplateIcon.objects.create(name=custom.name, svg=custom.svg)
        for role, value in definition.get('icons', {}).items():
            if value == str(custom.pk):
                definition['icons'][role] = str(shared.pk)
        for settings in definition.get('blockStyles', {}).values():
            if settings.get('icon') == str(custom.pk):
                settings['icon'] = str(shared.pk)
    if content.get('design'):
        content['design'] = deepcopy(definition)
    # Shared photographs are immutable copies, independent of later draft edits.
    from .images import private_storage
    storage = private_storage()
    images = definition.setdefault('images', {})
    def photo(pk):
        asset = Asset.objects.get(pk=pk, workspace=card.workspace, kind='image')
        with storage.open(asset.object_key, 'rb') as stream:
            image = TemplatePhoto.objects.create(name='Фото шаблона', image=stream.read())
        return str(image.pk)
    for slot, field in IMAGE_FIELDS.items():
        if content.get(field):
            images[slot] = photo(content[field])
    if 'galleryAssetIds' in content:
        definition.setdefault('carousel', {'visible': 1, 'height': 240, 'autoplay': False, 'interval': 3})
        definition['carousel']['photos'] = [photo(pk) for pk in content['galleryAssetIds']]
        for original, shared in zip(content['galleryAssetIds'], definition['carousel']['photos']):
            if content.get('mediaLinks', {}).get(original):
                content['mediaLinks'][shared] = content['mediaLinks'][original]
            for block in content.get('textBlocks', []):
                for element in block.get('items', []):
                    if element.get('kind') == 'photo' and element.get('photoId') == original:
                        element['photoId'] = shared
    from .designs import validate_design
    validate_design(definition)
    content['design'] = deepcopy(definition)
    item.name = metadata['name']
    item.description = metadata['description']
    item.category = metadata['category']
    item.draft = deepcopy(definition)
    item.published = definition
    item.published_content = content
    item.status = 'published'
    item.version += 1
    item.published_version += 1
    item.save()
    return item


def customer_content(item, content, workspace, saved_keys, *, complete=False):
    """Clone published cards completely on creation; retain data on restyling."""
    from .button_builder import initial_buttons
    from .button_icons import all_buttons
    from .images import private_storage
    from .validation import validate_content
    blueprint = item.published_content
    content = deepcopy(content)
    if complete:
        from .image_slots import IMAGE_FIELDS
        design = deepcopy(content['design'])
        content = deepcopy(blueprint)
        content.update(design=design, accent=design['accent'])
        # Published template photos are immutable shared copies. Keep their
        # references in the design instead of the author's private image IDs.
        for field in [*IMAGE_FIELDS.values(), 'galleryAssetIds']:
            content.pop(field, None)
    else:
        # Appearance belongs to the selected template, even when the customer
        # already has typography or disclosure settings in their card.
        for key in ('blockSettings', 'blockTitles', 'gallerySettings', 'buttonSettings'):
            if key in blueprint:
                content[key] = deepcopy(blueprint[key])
            else:
                content.pop(key, None)
        if blueprint.get('buttonLayout'):
            content['buttonLayout'] = blueprint['buttonLayout']
        pairs = [*zip(content.get('buttons', []), blueprint.get('buttons', [])),
                 *zip(content.get('daisy', {}).get('items', []), blueprint.get('daisy', {}).get('items', []))]
        for current, sample in pairs:
            for key in ('style', 'icon', 'appearance'):
                if key in sample:
                    current[key] = deepcopy(sample[key])
                else:
                    current.pop(key, None)
        if blueprint.get('textBlocks'):
            content['textBlocks'] = deepcopy(blueprint['textBlocks'])
        if blueprint.get('layout'):
            content['layout'] = deepcopy(blueprint['layout'])
        if not initial_buttons(content):
            content.update(buttonLayout='tiles', buttons=deepcopy(blueprint.get('buttons', [])))
            for button in content['buttons']:
                button['value'] = ''
                button.pop('extension', None)
        if blueprint.get('daisy') and not content.get('daisy'):
            content['daisy'] = deepcopy(blueprint['daisy'])
            for button in content['daisy']['items']:
                button['value'] = ''
                button.pop('extension', None)
        if blueprint.get('typography'):
            from .typography import text_for
            content['typography'] = deepcopy(blueprint['typography'])
            for key, style in content['typography'].get('fields', {}).items():
                if text_for(content, key) != text_for(blueprint, key):
                    style.pop('runs', None)
        else:
            content.pop('typography', None)
    if not complete:
        gallery = set(content.get('galleryAssetIds', content.get('design', {}).get('carousel', {}).get('photos', [])))
        for block in content.get('textBlocks', []):
            if 'items' in block:
                block['items'] = [element for element in block['items'] if (element.get('kind') != 'button' or element.get('buttonIndex', -1) < len(content.get('buttons', []))) and (element.get('kind') != 'photo' or element.get('photoId') in gallery)]
    # Copy private uploads into the customer's workspace, once per source icon.
    copied = {}
    storage = private_storage()
    editor = item.editing_card
    from .element_blocks import copy_element_assets
    copy_element_assets(content, workspace, editor.workspace, saved_keys)
    if complete and content.get('document', {}).get('assetId'):
        from django.db.models import Sum
        from .services import active_subscription
        source = Asset.objects.filter(pk=content['document']['assetId'], workspace=editor.workspace, kind='pdf').first()
        if source is None:
            raise ValidationError('Документ шаблона недоступен.')
        used = (Asset.objects.filter(workspace=workspace).aggregate(n=Sum('bytes'))['n'] or 0) + (ButtonIconAsset.objects.filter(workspace=workspace).aggregate(n=Sum('bytes'))['n'] or 0)
        if used + source.bytes > (50 if active_subscription(workspace) else 10)*1024*1024:
            raise ValidationError('Недостаточно места для документа шаблона.')
        with storage.open(source.object_key, 'rb') as stream:
            key = storage.save(f'{workspace.pk}/{uuid.uuid4().hex}.pdf', ContentFile(stream.read()))
        saved_keys.append(key)
        document = Asset.objects.create(workspace=workspace, object_key=key, kind='pdf', bytes=source.bytes,
                                        width=source.width, height=source.height)
        content['document']['assetId'] = str(document.pk)
    for button in all_buttons(content):
        icon = button.get('icon', {})
        if icon.get('source') != 'custom':
            continue
        old_id = icon['customAssetId']
        if old_id not in copied:
            source = ButtonIconAsset.objects.filter(pk=old_id, workspace=editor.workspace).first()
            if source is None:
                continue  # An existing customer's icon is validated in their workspace below.
            from django.db.models import Sum
            from .services import active_subscription
            used = (ButtonIconAsset.objects.filter(workspace=workspace).aggregate(n=Sum('bytes'))['n'] or 0) + (Asset.objects.filter(workspace=workspace).aggregate(n=Sum('bytes'))['n'] or 0)
            if ButtonIconAsset.objects.filter(workspace=workspace).count() >= 100 or used + source.bytes > (50 if active_subscription(workspace) else 10)*1024*1024:
                raise ValidationError('Недостаточно места для иконок шаблона.')
            with storage.open(source.object_key, 'rb') as stream:
                key = storage.save(f'button-icons/{workspace.pk}/{uuid.uuid4().hex}', ContentFile(stream.read()))
            saved_keys.append(key)
            copy = ButtonIconAsset.objects.create(workspace=workspace, object_key=key, mime=source.mime,
                                                 bytes=source.bytes, monochrome=source.monochrome)
            copied[old_id] = str(copy.pk)
        icon['customAssetId'] = copied[old_id]
    validate_content(content, workspace=workspace)
    return content
