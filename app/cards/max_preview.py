"""Deterministic share artwork from published content and local media only."""
from io import BytesIO
from functools import cache
import re

from django.conf import settings
from PIL import Image, ImageDraw, ImageFont, ImageOps

from .images import private_storage
from .models import Asset, TemplatePhoto


def published_photo(card):
    content = card.published_revision.content
    for slot in ('avatar', 'logo', 'header'):
        pk = content.get(slot + 'AssetId')
        if pk:
            asset = Asset.objects.filter(pk=pk, workspace_id=card.workspace_id, kind='image').first()
            if asset:
                try:
                    with private_storage().open(asset.object_key, 'rb') as stream, Image.open(stream) as photo:
                        return photo.convert('RGBA')
                except (OSError, ValueError):
                    pass
        shared = content.get('design', {}).get('images', {}).get(slot)
        if shared:
            photo = TemplatePhoto.objects.filter(pk=shared).first()
            if photo:
                try:
                    with Image.open(BytesIO(photo.image)) as image:
                        return image.convert('RGBA')
                except (OSError, ValueError):
                    pass


def artwork(card):
    content = card.published_revision.content
    accent = content.get('accent', '#2457db')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', accent):
        accent = '#2457db'
    image = Image.new('RGB', (1200, 630), '#f3f5f7')
    draw = ImageDraw.Draw(image)
    font_path = str(settings.BASE_DIR / 'static/fonts/golos-text.ttf')
    @cache
    def font(size):
        return ImageFont.truetype(font_path, size)
    draw.rounded_rectangle((24, 24, 1176, 606), radius=32, fill='white')
    photo = published_photo(card)
    name = ' '.join(str(content.get('name') or 'Визитка').split())
    if photo is not None:
        photo = ImageOps.fit(photo, (470, 518), method=Image.Resampling.LANCZOS)
        backdrop = Image.new('RGB', photo.size, 'white')
        backdrop.paste(photo, mask=photo.getchannel('A'))
        mask = Image.new('L', photo.size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, 469, 517), radius=24, fill=255)
        image.paste(backdrop, (56, 56), mask)
    else:
        draw.rounded_rectangle((56, 56, 526, 574), radius=24, fill=accent)
        draw.text((291, 315), name[:1].upper(), font=font(160), fill='white', anchor='mm')

    def lines(text, size, width, limit):
        result, current = [], ''
        for word in str(text).split():
            candidate = (current + word).strip()
            if current and draw.textlength(candidate, font=font(size)) > width:
                result.append(current)
                current = ''
            # Normal words stay intact. Split only a word wider than the column.
            for char in word:
                if draw.textlength(current + char, font=font(size)) > width:
                    result.append(current)
                    current = ''
                current += char
            current += ' '
        if current.strip():
            result.append(current.strip())
        if len(result) > limit:
            result = result[:limit]
            while draw.textlength(result[-1] + '…', font=font(size)) > width:
                result[-1] = result[-1][:-1]
            result[-1] += '…'
        return result

    draw.text((578, 86), 'ЭЛЕКТРОННАЯ ВИЗИТКА', font=font(20), fill='#627080')
    y = 176
    for line in lines(name, 48, 540, 3):
        draw.text((578, y), line.strip(), font=font(48), fill='#182a3a')
        y += 58
    y += 14
    subtitle = ' · '.join(str(content.get(key) or '') for key in ('title', 'company') if content.get(key))
    for line in lines(subtitle, 26, 540, 2):
        draw.text((578, y), line.strip(), font=font(26), fill='#627080')
        y += 36
    draw.rounded_rectangle((578, 500, 640, 506), radius=3, fill=accent)
    draw.text((578, 528), 'VISIOOO', font=font(26), fill='#182a3a')
    output = BytesIO()
    image.save(output, format='PNG', optimize=True)
    return output.getvalue()
