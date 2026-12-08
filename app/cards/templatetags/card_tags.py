from django import template
from cards.socials import social_links

register = template.Library()
register.filter('social_links', social_links)


@register.simple_tag(takes_context=True)
def block_title(context, content, key, fallback='', text_key=''):
    from django.utils.html import format_html
    from cards.typography import render_text
    titles = content.get('blockTitles', {})
    text = titles.get(key, fallback) or ''
    # Explicit empty titles hide inherited headings; deleting the override restores them.
    rendered = render_text(content, text_key, text) if text_key else text
    alias = 'data-map-title' if key == 'map' else 'data-disclosure-title' if key.startswith('text-') else ''
    return format_html('<span class="card-block-title" role="heading" aria-level="2" data-block-title="{}" data-title-default="{}"{}{}>{}</span>',
                       key, fallback or '', format_html(' {}', alias) if alias else '', ' hidden' if not text else '', rendered)


@register.simple_tag
def cover_position(content):
    from django.utils.html import format_html
    position = content.get('layout', {}).get('coverPosition')
    if not position: return ''
    return format_html(';--cover-position-x:{}%;--cover-position-y:{}%', position['x'], position['y'])


@register.simple_tag
def rich_text(content, key, text):
    from cards.typography import render_text
    return render_text(content, key, text)


@register.simple_tag
def avatar_crop_style(content):
    from django.utils.html import format_html
    crop = content.get('layout', {}).get('avatarCrop', {'x': 50, 'y': 50, 'zoom': 1})
    return format_html(';--avatar-crop-x:{}%;--avatar-crop-y:{}%;--avatar-crop-zoom:{}', crop['x'], crop['y'], crop['zoom'])


@register.simple_tag
def rich_button_text(content, group, index, text):
    return rich_text(content, f'{group}.{index}', text)


@register.simple_tag
def business_info(content):
    from cards.card_features import business_display
    return business_display(content.get('business', {}))


@register.simple_tag
def business_style(content):
    import re
    from django.utils.html import format_html
    from cards.designs import contrast
    background = content.get('business', {}).get('background', '')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', background):
        return ''
    foreground = '#000000' if contrast(background, '#000000') >= contrast(background, '#ffffff') else '#ffffff'
    return format_html('--work-bg:{};--work-text:{};--work-accent:{}', background, foreground, foreground)


@register.simple_tag
def primary_action_href(content):
    from cards.card_features import action_href
    return action_href(content.get('primaryAction'))


@register.simple_tag
def customer_blocks(content, visual_editor=False):
    blocks = list(content['design']['blocks'])
    if not visual_editor and 'save' in blocks:
        blocks.remove('save')
        profile = [index for index, key in enumerate(blocks) if key in ('identity','bio')]
        blocks.insert(max(profile)+1 if profile else 0, 'save')
    return blocks


@register.simple_tag(takes_context=True)
def card_buttons(context):
    content = context['content']
    grouped = {item['buttonIndex'] for block in content.get('textBlocks', []) for item in block.get('items', []) if item.get('kind') == 'button'}
    return [button for button in button_items(context, content.get('buttons', [])) if button['index'] not in grouped]


@register.simple_tag(takes_context=True)
def daisy_buttons(context):
    return button_items(context, context['content'].get('daisy', {}).get('items', []))


def button_items(context, items):
    from django.templatetags.static import static
    from cards.button_builder import TYPES
    result = []
    from cards.icon_presentation import resources, present
    libraries,assets=resources(items)
    for index, item in enumerate(items):
        kind = item['kind']; value = item['value']; external = kind not in ('phone','other_phone','email')
        if kind in ('phone','other_phone'): href = 'tel:' + value + (';ext='+item['extension'] if item.get('extension') else '')
        elif kind == 'email': href = 'mailto:' + value
        elif kind == 'file' and not value: href = document_url(context); external = False
        else: href = value
        if not value and kind != 'file':
            href = '#' if context.get('preview') or context.get('template_preview') else ''
        if href:
            result.append({**item, 'index':index, 'href':href, 'icon':static('icons/'+TYPES[kind]['icon']+'.svg'),
                           'external':external, 'download':kind == 'file', 'accessible_label':item['label'] or TYPES[kind]['label'],
                           'icon_view':present(item,context,libraries,assets) if 'icon' in item else None})
    return result


@register.simple_tag
def button_visual_attributes(button):
    from django.utils.html import format_html
    from cards.button_styles import style_css
    icon = button.get('icon_view') or {}
    style = button.get('style', {})
    css = ';'.join(filter(None, [icon.get('style', ''), style_css(style)]))
    opacity = format_html(' data-background-opacity="{}"', style['backgroundOpacity']) if 'backgroundOpacity' in style else ''
    return format_html('style="{}" data-icon-position="{}" data-custom-button="{}" data-button-variant="{}" data-button-text-wrap="{}" data-button-font-size="{}"{}',
                       css, icon.get('position', 'left'), 'true' if set(style)-{'fontSize','textWrap','backgroundOpacity'} else 'false', style.get('variant', 'filled'),
                       style.get('textWrap','auto'), 'true' if 'fontSize' in style else 'false', opacity)


@register.simple_tag(takes_context=True)
def action_button(context, role):
    from django.templatetags.static import static
    from cards.icon_presentation import resources, present
    content = context['content']
    value = content.get('buttonSettings', {}).get(role, {})
    fallback = design_icon(content.get('design', {}), 'save') if role == 'save' else static('icons/link.svg')
    label = value.get('label', content.get('design', {}).get('saveLabel', 'Сохранить контакт')) if role == 'save' else content.get('primaryAction', {}).get('label', '')
    item = {'kind':role, 'value':'', 'label':label, **value}
    libraries, assets = resources([item])
    return {**item, 'icon':fallback, 'icon_view':present(item, context, libraries, assets) if value.get('icon') else None,
            'configured':bool(value)}


@register.simple_tag(takes_context=True)
def block_icon_buttons(context):
    from cards.icon_presentation import resources, present
    items=[{'kind':role, 'value':'', **value} for role,value in context['content'].get('buttonSettings',{}).items()
           if role not in ('save','primary') and value.get('icon')]
    libraries, assets=resources(items)
    return [{'role':item['kind'], 'icon_view':present(item,context,libraries,assets)} for item in items]


@register.simple_tag
def contact_label(content, kind):
    return content.get(kind+'Label', content.get('design', {}).get(kind+'Label', {'phone':'Позвонить','email':'Написать'}[kind]))


@register.simple_tag(takes_context=True)
def block_visible(context, content, key):
    from cards.client_content import block_has_content
    # Demo PDFs use a public example URL rather than a customer's private asset.
    if key=='document' and context.get('example_pdf_url'):
        return True
    return block_has_content(content, key)

@register.filter
def design_style(value):
    from cards.designs import css
    return css(value)

@register.simple_tag
def design_icon(design, role):
    from django.urls import reverse
    from django.templatetags.static import static
    pk = design.get('icons', {}).get(role)
    return reverse('template_icon', args=[pk]) if pk else static(f'icons/{role}.svg')

@register.filter
def design_icons(design):
    import json
    from cards.designs import ICON_ROLES
    return json.dumps({key: design_icon(design, key) for key, _ in ICON_ROLES})

@register.simple_tag
def design_block(design, key):
    from cards.designs import block_settings
    return block_settings(design, key)


@register.simple_tag
def frame_style(design, key):
    from cards.designs import frame_css
    return frame_css(design,key)


@register.filter
def corner_style(corners):
    return ' '.join(f'{int(v)}px' for v in corners) if corners else ''


@register.simple_tag(takes_context=True)
def card_image(context, slot):
    from cards.image_slots import IMAGE_FIELDS
    from django.urls import reverse
    from django.templatetags.static import static
    content=context['content']; examples=context.get('example_assets')
    pk=content.get(IMAGE_FIELDS[slot]); card=context.get('card')
    if pk and context.get('template_preview'):
        return reverse('template_asset', args=[context['template_preview'].pk, pk])
    if pk and not examples and card:
        return reverse('preview_asset',args=[card.pk,pk]) if context.get('preview') else reverse('public_asset',args=[card.public_id,pk])
    shared=content.get('design',{}).get('images',{}).get(slot)
    if shared:return reverse('template_photo',args=[shared])
    return static(examples[slot]) if examples and examples.get(slot) else ''


@register.filter
def image_preview(url):
    url=str(url or '')
    return url+('&' if '?' in url else '?')+'size=preview' if url.startswith(('/c/','/app/cards/','/app/templates/','/template-photos/')) else url


@register.simple_tag(takes_context=True)
def gallery_images(context):
    links = context['content'].get('mediaLinks', {})
    return [{**slide,'preview_url':image_preview(slide['url']),'href':links.get(str(slide.get('id')), '')} for slide in _gallery_images(context)]


@register.simple_tag
def gallery_playback(content, kind):
    fallback = content.get('design', {}).get('carousel', {}) if kind == 'photos' else {}
    return {**{'autoplay':False,'interval':3}, **{key:value for key,value in fallback.items() if key in ('autoplay','interval')}, **content.get('gallerySettings', {}).get(kind, {})}


@register.simple_tag(takes_context=True)
def element_items(context, block):
    from django.urls import reverse
    card = context.get('card'); result = []
    buttons = {button['index']:button for button in button_items(context, context['content'].get('buttons', []))} if any(item.get('kind') == 'button' for item in block.get('items', [])) else {}
    photos = {photo['id']:photo for photo in _all_gallery_images(context)} if any(item.get('kind') == 'photo' for item in block.get('items', [])) else {}
    if context.get('template_preview'):
        for pk in context['content'].get('design', {}).get('carousel', {}).get('photos', []):
            photos.setdefault(pk, {'id':pk, 'url':reverse('template_photo', args=[pk])})
    for item in block.get('items', []):
        if item.get('kind') == 'photo':
            photo = photos.get(item.get('photoId'))
            if photo: result.append({**item, 'kind':'image', 'url':photo['url'], 'preview_url':image_preview(photo['url']), 'href':context['content'].get('mediaLinks', {}).get(item['photoId'], '')})
            continue
        if item.get('kind') == 'button':
            button = buttons.get(item.get('buttonIndex'))
            if button: result.append({**item, 'button':button})
            continue
        url = item.get('url', '')
        if item.get('assetId'):
            if context.get('template_preview'):
                url = reverse('template_asset', args=[context['template_preview'].pk, item['assetId']])
            elif card:
                url = reverse('preview_asset', args=[card.pk,item['assetId']]) if context.get('preview') else reverse('public_asset',args=[card.public_id,item['assetId']])
        result.append({**item,'url':url,'preview_url':image_preview(url)})
    for index, element in enumerate(result):
        if element['kind'] == 'image' and element.get('action'):
            action = element['action']
            element['href'] = action['target'] if action['kind'] == 'link' else 'tel:' + action['target'] if action['kind'] == 'phone' else ''
            element['block_target'] = action['target'] if action['kind'] == 'block' else ''
        if element['kind'] == 'button':
            element['grid_start'] = index == 0 or result[index-1]['kind'] != 'button'
            element['grid_end'] = index+1 == len(result) or result[index+1]['kind'] != 'button'
    return result


def _all_gallery_images(context):
    from django.urls import reverse
    content=context['content']; card=context.get('card')
    if context.get('template_preview') and 'galleryAssetIds' in content:
        return [{'id':pk, 'url':reverse('template_asset',args=[context['template_preview'].pk,pk])} for pk in content['galleryAssetIds']]
    if context.get('example_gallery'):
        return context['example_gallery']
    if 'galleryAssetIds' in content and card and not context.get('example_assets'):
        return [{'id':pk,'url':reverse('preview_asset',args=[card.pk,pk]) if context.get('preview') else reverse('public_asset',args=[card.public_id,pk])} for pk in content['galleryAssetIds']]
    return [{'id':pk,'url':reverse('template_photo',args=[pk])} for pk in content.get('design',{}).get('carousel',{}).get('photos',[])]


@register.simple_tag(takes_context=True)
def element_gallery(context):
    return _all_gallery_images(context)


def _gallery_images(context):
    grouped = {item['photoId'] for block in context['content'].get('textBlocks', []) for item in block.get('items', []) if item.get('kind') == 'photo'}
    if context.get('template_preview'):
        content = context['content']
        grouped |= {original for original, shared in zip(content.get('galleryAssetIds', []), content.get('design', {}).get('carousel', {}).get('photos', [])) if shared in grouped}
    return [photo for photo in _all_gallery_images(context) if photo['id'] not in grouped]


@register.simple_tag
def video_player(content):
    from cards.blocks import video_items, video_player_url
    videos = video_items(content)
    return video_player_url(videos[0]['url'], videos[0].get('embedUrl', '')) if videos else ''


@register.simple_tag
def card_videos(content):
    from cards.blocks import video_items, video_player_url, video_aspect
    return [{**item, 'player_url': video_player_url(item['url'], item.get('embedUrl', '')),
             'aspect': video_aspect(item['url'])} for item in video_items(content)]


@register.simple_tag
def address_map(content):
    from cards.blocks import map_embed
    return map_embed(content.get('map', {}))


@register.simple_tag(takes_context=True)
def document_url(context):
    from django.urls import reverse
    if context.get('example_pdf_url'):
        return context['example_pdf_url']
    pk = context['content'].get('document', {}).get('assetId')
    if pk and context.get('template_preview'):
        return reverse('template_asset', args=[context['template_preview'].pk, pk])
    card = context.get('card')
    if not pk or not card: return ''
    return reverse('preview_asset', args=[card.pk, pk]) if context.get('preview') else reverse('public_asset', args=[card.public_id, pk])
