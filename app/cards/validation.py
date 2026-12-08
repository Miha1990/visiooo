import json
import math
from pathlib import Path
from urllib.parse import urlsplit
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator, validate_email
from jsonschema import Draft202012Validator, FormatChecker
from .image_slots import IMAGE_FIELDS, content_asset_ids

SCHEMA = json.loads((Path(__file__).resolve().parents[2] / 'card.schema.json').read_text(encoding='utf-8'))
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())


def validate_content(content, workspace=None, *, allow_empty_buttons=True):
    errors = sorted(VALIDATOR.iter_errors(content), key=lambda error: str(error.path))
    if errors:
        raise ValidationError('Проверьте содержимое: ' + '; '.join(
            f'{" / ".join(map(str, error.path))}: {error.message}' for error in errors))
    from .card_features import validate_features
    validate_features(content)
    from .photo_crops import validate_avatar_crop
    validate_avatar_crop(content.get('layout', {}).get('avatarCrop'))
    from .typography import validate_typography
    blocks = content.get('textBlocks', [])
    if len({block['id'] for block in blocks}) != len(blocks):
        raise ValidationError('Текстовые блоки должны иметь разные идентификаторы.')
    if any(ord(char) < 32 and char not in '\n\r\t' for block in blocks for char in block['text']):
        raise ValidationError('Текст блока содержит недопустимые символы.')
    if any(ord(char) < 32 for block in blocks for char in block.get('title', '')):
        raise ValidationError('Заголовок раскрывающегося списка должен быть одной строкой.')
    validate_typography(content)
    from .element_blocks import validate_elements
    validate_elements(content)
    from .button_icons import validate_icon_resources
    validate_icon_resources(content,workspace)
    if content.get('daisy'):
        from .button_builder import clean_buttons
        if clean_buttons(content['daisy']['items'], allow_empty=allow_empty_buttons) != content['daisy']['items']:
            raise ValidationError('Проверьте контакты в блоке «Ромашка».')
        if any(ord(c) < 32 for c in content['daisy']['label']):
            raise ValidationError('Название «Ромашки» должно быть одной строкой.')
    if content.get('design'):
        from .designs import validate_design, contrast
        validate_design(content['design'])
        if content['design']['buttonStyle'] == 'outline' and contrast(content['accent'], content['design']['background']) < 4.5:
            raise ValidationError('Цвет контурных кнопок должен хорошо отличаться от фона.')
    if 'buttons' in content:
        from .button_builder import clean_buttons
        if clean_buttons(content['buttons'], allow_empty=allow_empty_buttons) != content['buttons']:
            raise ValidationError('Проверьте номера телефонов и ссылки в кнопках.')
    from .models import Asset
    from .blocks import video_items, video_player_url
    for video in video_items(content):
        if video.get('url'):
            video_player_url(video['url'], video.get('embedUrl', ''))
        else:
            raise ValidationError('Укажите ссылку для каждого видео.')
    if content.get('video', {}).get('embedUrl') and not content['video'].get('url'):
        raise ValidationError('Сначала укажите ссылку на видео.')
    location = content.get('map', {})
    if ('latitude' in location) != ('longitude' in location):
        raise ValidationError('Укажите обе координаты точки.')
    if any(not math.isfinite(location[key]) for key in ('latitude','longitude') if key in location):
        raise ValidationError('Координаты должны быть конечными числами.')
    pdfs = {content.get('document', {}).get('assetId')} | {item.get('assetId') for block in blocks for item in block.get('items', []) if item.get('kind') == 'pdf'}
    image_ids = {content.get(field) for field in IMAGE_FIELDS.values()} | set(content.get('galleryAssetIds', [])) | {item.get('assetId') for block in blocks for item in block.get('items', []) if item.get('kind') == 'image'}
    if (pdfs & image_ids) - {None}:
        raise ValidationError('PDF нельзя использовать вместо фотографии.')
    ids = content_asset_ids(content)
    assets = {str(asset.pk):asset.kind for asset in Asset.objects.filter(pk__in=ids, workspace=workspace)} if workspace else {}
    if any(assets.get(asset_id) != ('pdf' if asset_id in pdfs else 'image') for asset_id in ids):
        raise ValidationError('Файл недоступен. Загрузите его в своём аккаунте.')
    if content.get('email'):
        validate_email(content['email'])
    urls = [link['url'] for link in content['links']]
    urls.extend(content.get('socials', {}).values())
    if content.get('website'):
        urls.append(content['website'])
    for url in urls:
        URLValidator(schemes=['http', 'https'])(url)
        parsed = urlsplit(url)
        if parsed.username or parsed.password or any(ord(c) < 32 for c in url):
            raise ValidationError('Ссылки не должны содержать логин, пароль или управляющие символы.')
    # All action buttons use white text. Enforce WCAG AA contrast on the server.
    channels = [int(content['accent'][i:i+2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
    luminance = sum(a * b for a, b in zip(linear, (0.2126, 0.7152, 0.0722)))
    if 1.05 / (luminance + 0.05) < 4.5:
        raise ValidationError('Выберите более тёмный акцентный цвет для читаемого текста кнопок.')
    return content
