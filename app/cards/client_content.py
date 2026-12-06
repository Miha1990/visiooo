"""Customer media controls preserve validated content and responsive sizes."""
from copy import deepcopy
import json
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from .services import own_card, save_card, Conflict


def available_blocks(content):
    design = content.get('design')
    if design:
        return set(design['blocks']) - set(design['hidden'])
    return {'cover','avatar','identity','bio','save','contacts','socials','carousel','video','document','map'}


def block_has_content(content, key):
    images = content.get('design', {}).get('images', {})
    if key == 'cover': return bool(content.get('headerAssetId') or content.get('logoAssetId') or images.get('header'))
    if key == 'avatar': return bool(content.get('avatarAssetId') or images.get('avatar'))
    if key == 'bio': return bool(content.get('bio', '').strip())
    if key == 'contacts':
        if content.get('buttonLayout') == 'tiles':
            return any(item['kind'] != 'file' or item['value'] or content.get('document', {}).get('assetId') for item in content.get('buttons', []))
        return bool(content.get('phone') or content.get('email') or content.get('links'))
    if key == 'socials': return False if content.get('buttonLayout') == 'tiles' else bool(content.get('socials') or content.get('website'))
    if key == 'carousel':
        grouped = {item['photoId'] for block in content.get('textBlocks', []) for item in block.get('items', []) if item.get('kind') == 'photo'}
        grouped |= {original for original, shared in zip(content.get('galleryAssetIds', []), content.get('design', {}).get('carousel', {}).get('photos', [])) if shared in grouped}
        return any(photo_id not in grouped for photo_id in (content['galleryAssetIds'] if 'galleryAssetIds' in content else content.get('design', {}).get('carousel', {}).get('photos', [])))
    if key == 'video':
        from .blocks import video_items
        return bool(video_items(content))
    if key == 'document':
        standalone = content.get('buttonLayout') != 'tiles' or 'document' in content.get('layout', {}).get('order', [])
        return standalone and bool(content.get('document', {}).get('assetId'))
    if key == 'map': return bool(content.get('map', {}).get('address', '').strip())
    return True


@login_required
@require_POST
def media(request, pk):
    card = own_card(request.user, pk)
    ajax = 'application/json' in request.headers.get('Accept', '')
    try:
        version = int(request.POST.get('draft_version', '0'))
        if version != card.draft_version: raise Conflict('Черновик изменился. Обновите страницу.')
        operation = request.POST.get('operation')
        if operation == 'element':
            from .element_blocks import upload_element
            upload = request.FILES.get('file')
            if not upload: raise ValidationError('Выберите PDF или фотографию.')
            upload_element(request.user, pk, version, request.POST.get('block_id'), upload)
            card.refresh_from_db()
            return JsonResponse({'version':card.draft_version, 'blocks':card.draft.get('textBlocks', [])})
        key = 'carousel' if operation in ('gallery','remove_photo','earlier','later','reorder_gallery') else 'document'
        from .template_cards import editor_content
        editable = editor_content(card.draft) if card.template_id else card.draft
        if key not in available_blocks(editable):
            raise ValidationError('В выбранном шаблоне этот блок недоступен. Выберите другой шаблон.')
        if operation in ('gallery','pdf'):
            upload = request.FILES.get('file')
            if not upload: raise ValidationError('Выберите файл.')
            if operation == 'gallery':
                from .visual_views import upload_gallery_many
                upload_gallery_many(request.user, pk, version, request.FILES.getlist('file'))
            else:
                from .blocks import upload_pdf
                upload_pdf(request.user, pk, version, upload)
        else:
            content = deepcopy(card.draft)
            if operation == 'remove_pdf':
                from .element_blocks import document_referenced
                if not document_referenced(content): content.get('document', {}).pop('assetId', None)
                if content.get('layout', {}).get('order'):
                    content['layout']['order'] = [key for key in content['layout']['order'] if key != 'document']
            elif operation == 'reorder_gallery':
                order = json.loads(request.POST.get('order', '[]'))
                photos = content.get('galleryAssetIds', [])
                if not isinstance(order, list) or not all(isinstance(item, str) for item in order) or len(order) != len(photos) or len(set(order)) != len(order) or set(order) != set(photos):
                    raise ValidationError('Список фотографий изменился. Обновите страницу.')
                content['galleryAssetIds'] = order
            elif operation in ('remove_photo','earlier','later'):
                photos = content.get('galleryAssetIds', [])
                index = photos.index(request.POST.get('asset_id'))
                if operation == 'remove_photo':
                    photo_id = photos.pop(index)
                    for block in content.get('textBlocks', []):
                        if 'items' in block: block['items'] = [item for item in block['items'] if item.get('kind') != 'photo' or item.get('photoId') != photo_id]
                else:
                    target = index + (-1 if operation == 'earlier' else 1)
                    if 0 <= target < len(photos): photos[index], photos[target] = photos[target], photos[index]
            else:
                raise ValidationError('Неизвестное действие.')
            save_card(request.user, pk, version, content)
        if ajax:
            card.refresh_from_db()
            payload = {'version':card.draft_version,'gallery':card.draft.get('galleryAssetIds',[])}
            if card.draft.get('textBlocks'): payload['blocks'] = card.draft['textBlocks']
            return JsonResponse(payload)
        messages.success(request, 'Содержимое обновлено в черновике. Опубликуйте визитку, чтобы изменения стали видны посетителям.')
    except (ValueError, ValidationError, Conflict) as error:
        if ajax:
            return JsonResponse({'error':' '.join(error.messages) if isinstance(error, ValidationError) else str(error) if isinstance(error, Conflict) else 'Проверьте фотографии и обновите страницу.'},status=409 if isinstance(error, Conflict) else 400)
        messages.error(request, ' '.join(error.messages) if isinstance(error, ValidationError) else str(error) if isinstance(error, Conflict) else 'Проверьте файл и обновите страницу.')
    return redirect(f'/app/cards/{pk}/edit#content-blocks')
