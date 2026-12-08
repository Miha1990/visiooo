"""Independent collections of owned PDFs/images; old cards need no data migration."""
from copy import deepcopy
import uuid
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Sum
from .models import Asset, ButtonIconAsset
from .services import own_card, save_card, active_subscription, Conflict
from .images import private_storage, normalize_image


def document_referenced(content):
    """Removing a document block must not remove the file used by contact tiles."""
    return any(item.get('kind') == 'file' and not item.get('value')
               for item in [*content.get('buttons', []), *content.get('daisy', {}).get('items', [])])


def safe_link(value):
    from .button_builder import web_target
    cleaned = web_target(value)
    if cleaned != value:
        raise ValidationError('Используйте полную ссылку, начиная с https:// или http://.')
    return cleaned


def validate_elements(content):
    total = 0
    button_indices = set()
    element_ids = set()
    photo_ids = set()
    action_edges = {}
    gallery = set(content.get('galleryAssetIds', content.get('design', {}).get('carousel', {}).get('photos', [])))
    targets = {'bio', 'save', 'contacts', 'socials', 'carousel', 'video', 'document',
               'map', 'booking', 'business', 'daisy'} | {block['id'] for block in content.get('textBlocks', [])}
    for block in content.get('textBlocks', []):
        items = block.get('items', [])
        if items and block.get('type') != 'elements':
            raise ValidationError('Элементы можно добавлять только в блок с элементами.')
        total += len(items)
        if len({item['id'] for item in items}) != len(items):
            raise ValidationError('Элементы блока должны иметь разные идентификаторы.')
        for item in items:
            if item['id'] in element_ids:
                raise ValidationError('Элементы визитки должны иметь разные идентификаторы.')
            element_ids.add(item['id'])
            if item['kind'] == 'button':
                index = item.get('buttonIndex')
                if type(index) is not int or not 0 <= index < len(content.get('buttons', [])) or index in button_indices:
                    raise ValidationError('Контакт недоступен или уже размещён в другом блоке.')
                if any(key in item for key in ('assetId', 'url', 'href')):
                    raise ValidationError('Настройки контакта хранятся в самом контакте.')
                button_indices.add(index)
            elif 'buttonIndex' in item:
                raise ValidationError('Неверная ссылка на контакт.')
            if item['kind'] == 'photo':
                photo_id = item.get('photoId')
                if photo_id not in gallery or photo_id in photo_ids or any(key in item for key in ('assetId', 'url', 'href')):
                    raise ValidationError('Фотография недоступна или уже размещена в другом блоке.')
                photo_ids.add(photo_id)
            elif 'photoId' in item:
                raise ValidationError('Неверная ссылка на фотографию.')
            if item['kind'] in ('pdf', 'image') and not item.get('assetId'):
                raise ValidationError('Загрузите файл элемента.')
            if item['kind'] == 'link' and (not item.get('url') or item.get('assetId')):
                raise ValidationError('Укажите ссылку элемента.')
            for key in ('url', 'href'):
                if item.get(key): safe_link(item[key])
            if 'action' in item:
                if item['kind'] not in ('image', 'photo'):
                    raise ValidationError('Действие фотокнопки можно назначить только изображению.')
                action = item['action']
                if action['kind'] == 'link':
                    safe_link(action['target'])
                elif action['kind'] == 'phone':
                    import re
                    if not re.fullmatch(r'\+[1-9][0-9]{7,14}', action['target']):
                        raise ValidationError('Укажите телефон фотокнопки в международном формате, например +79991234567.')
                elif action['target'] not in targets or action['target'] == block['id']:
                    raise ValidationError('Выберите другой существующий блок для раскрытия фотокнопкой.')
                if action['kind'] == 'block':
                    action_edges.setdefault(block['id'], set()).add(action['target'])
    visiting, visited = set(), set()
    def visit(key):
        if key in visiting:
            raise ValidationError('Фотокнопки не могут раскрывать друг друга по кругу. Выберите другой блок.')
        if key in visited:
            return
        visiting.add(key)
        for target in action_edges.get(key, ()):
            visit(target)
        visiting.remove(key)
        visited.add(key)
    for key in action_edges:
        visit(key)
    if total > 100:
        raise ValidationError('В визитке доступно до 100 элементов.')
    for key, url in content.get('mediaLinks', {}).items():
        try: uuid.UUID(key)
        except ValueError: raise ValidationError('Неизвестная фотография для ссылки.')
        safe_link(url)


def upload_element(user, pk, version, block_id, upload):
    storage = private_storage(); key = None
    try:
        with transaction.atomic():
            from workspaces.models import Workspace
            card = own_card(user, pk)
            workspace = Workspace.objects.select_for_update().get(pk=card.workspace_id)
            card = own_card(user, pk)
            if card.draft_version != version: raise Conflict('Черновик изменился. Обновите страницу.')
            content = deepcopy(card.draft)
            block = next((b for b in content.get('textBlocks', []) if b['id'] == block_id and b.get('type') == 'elements'), None)
            if block is None: raise ValidationError('Сначала создайте блок с элементами.')
            if len(block.get('items', [])) >= 20: raise ValidationError('В блоке доступно до 20 элементов.')
            raw = upload.read(10 * 1024 * 1024 + 1)
            if raw.startswith(b'%PDF-'):
                if len(raw) > 10 * 1024 * 1024 or b'%%EOF' not in raw[-4096:]: raise ValidationError('Выберите PDF до 10 МБ.')
                data, kind, width, height = raw, 'pdf', 0, 0
            else:
                upload.seek(0)
                data, width, height = normalize_image(upload); kind = 'image'
            used = (Asset.objects.filter(workspace=workspace).aggregate(n=Sum('bytes'))['n'] or 0) + (ButtonIconAsset.objects.filter(workspace=workspace).aggregate(n=Sum('bytes'))['n'] or 0)
            if used + len(data) > (50 if active_subscription(workspace) else 10) * 1024 * 1024:
                raise ValidationError('Недостаточно места для файла.')
            key = storage.save(f'{workspace.pk}/{uuid.uuid4().hex}.' + ('pdf' if kind == 'pdf' else 'webp'), ContentFile(data))
            asset = Asset.objects.create(workspace=workspace, object_key=key, kind='pdf' if kind == 'pdf' else 'image', bytes=len(data), width=width, height=height)
            block.setdefault('items', []).append({'id':'item-'+uuid.uuid4().hex[:8], 'kind':kind, 'label':str(upload.name)[:100], 'assetId':str(asset.pk)})
            save_card(user, pk, version, content)
            return asset
    except Exception:
        if key: storage.delete(key)
        raise


def copy_element_assets(content, workspace, source_workspace, saved_keys):
    storage = private_storage(); copied = {}
    for block in content.get('textBlocks', []):
        for item in block.get('items', []):
            old = item.get('assetId')
            if not old: continue
            if old not in copied:
                source = Asset.objects.filter(pk=old, workspace=source_workspace).first()
                if source is None: continue
                used = (Asset.objects.filter(workspace=workspace).aggregate(n=Sum('bytes'))['n'] or 0) + (ButtonIconAsset.objects.filter(workspace=workspace).aggregate(n=Sum('bytes'))['n'] or 0)
                if used + source.bytes > (50 if active_subscription(workspace) else 10)*1024*1024:
                    raise ValidationError('Недостаточно места для элементов шаблона.')
                with storage.open(source.object_key, 'rb') as stream:
                    key = storage.save(f'{workspace.pk}/{uuid.uuid4().hex}', ContentFile(stream.read()))
                saved_keys.append(key)
                copy = Asset.objects.create(workspace=workspace, object_key=key, kind=source.kind, bytes=source.bytes, width=source.width, height=source.height)
                copied[old] = str(copy.pk)
            item['assetId'] = copied[old]
