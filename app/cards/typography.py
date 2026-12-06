"""Bounded text formatting: plain Unicode text plus styled ranges, never HTML."""
from django.core.exceptions import ValidationError
from django.utils.html import escape, format_html, format_html_join

FONTS = {'default': ('Как в оформлении', 'inherit'),
         'golos': ('Golos Text', '"Golos Text",sans-serif'),
         'montserrat': ('Montserrat', 'Montserrat,sans-serif'),
         'lora': ('Lora', 'Lora,serif'), 'oswald': ('Oswald', 'Oswald,sans-serif')}


def remap_runs(runs, before, after):
    start = suffix = 0
    while start < min(len(before), len(after)) and before[start] == after[start]:
        start += 1
    while suffix < min(len(before), len(after)) - start and before[-suffix-1] == after[-suffix-1]:
        suffix += 1
    old_end, new_end, delta = len(before)-suffix, len(after)-suffix, len(after)-len(before)
    result = []
    for run in runs:
        if run['end'] <= start:
            result.append(dict(run))
        elif run['start'] >= old_end:
            result.append({**run, 'start':run['start']+delta, 'end':run['end']+delta})
        else:
            if run['start'] < start:
                result.append({**run, 'end':start})
            if run['end'] > old_end:
                result.append({**run, 'start':new_end, 'end':run['end']+delta})
    return [run for run in result if 0 <= run['start'] < run['end'] <= len(after)]


def text_for(content, key):
    title_key = {'carouselTitle':'carousel', 'mapTitle':'map', 'socialLabel':'socials'}.get(key)
    if title_key in content.get('blockTitles', {}):
        return content['blockTitles'][title_key]
    if key.startswith('text-'):
        return next((block['text'] for block in content.get('textBlocks', []) if block['id'] == key), '')
    if key in ('name', 'title', 'company', 'bio'):
        return content.get(key, '')
    if '.' in key:
        group, raw = key.split('.')
        index = int(raw)
        if group == 'button':
            items = content.get('buttons', [])
        elif group == 'daisy':
            items = content.get('daisy', {}).get('items', [])
        else:
            from .blocks import video_items
            items = video_items(content)
        if index >= len(items):
            return ''
        return (items[index].get('title') or 'Видео') if group == 'video' else items[index].get('label', '')
    paths = {'mapTitle': ('map', 'title'), 'mapAddress': ('map', 'address'),
             'documentLabel': ('document', 'label'), 'businessStatus': ('business', 'status'),
             'actionLabel': ('primaryAction', 'label'), 'daisyLabel': ('daisy', 'label')}
    if key in paths:
        group, field = paths[key]
        if key == 'businessStatus':
            from .card_features import business_display
            return business_display(content.get('business', {}))['status']
        return content.get(group, {}).get(field) or ('Скачать прайс-лист (PDF)' if key == 'documentLabel' else '')
    if key == 'carouselTitle':
        return content.get('design', {}).get('carousel', {}).get('title', '')
    if key == 'saveLabel' and 'label' in content.get('buttonSettings', {}).get('save', {}):
        return content['buttonSettings']['save']['label']
    defaults = {'saveLabel': 'Сохранить контакт', 'phoneLabel': 'Позвонить', 'emailLabel': 'Написать', 'socialLabel': 'Соцсети и сайт'}
    return content.get(key, content.get('design', {}).get(key, defaults.get(key, '')))


def validate_typography(content):
    total = 0
    for key, style in content.get('typography', {}).get('fields', {}).items():
        end = 0
        text = text_for(content, key)
        for run in style.get('runs', []):
            total += 1
            if run.get('href'):
                from .element_blocks import safe_link
                safe_link(run['href'])
                if key.startswith(('button.', 'daisy.')) or key in ('saveLabel','phoneLabel','emailLabel','documentLabel','actionLabel'):
                    raise ValidationError('Ссылку можно вставить в текст, но не внутрь другой кнопки.')
            if run['start'] < end or run['end'] <= run['start'] or run['end'] > len(text):
                raise ValidationError('Оформление выделенного текста устарело. Выделите нужные буквы заново.')
            end = run['end']
    if total > 3000:
        raise ValidationError('Слишком много выделений. Примените оформление ко всему тексту.')


def render_text(content, key, text):
    text = str(text or '')
    style = content.get('typography', {}).get('fields', {}).get(key, {})
    if not style:
        return escape(text)
    css = []
    if style.get('font') in FONTS and style['font'] != 'default':
        css.append('--text-font:' + FONTS[style['font']][1])
    if style.get('color'):
        css.append('--text-color:' + style['color'])
    if style.get('fontSize'):
        css.append('--text-size:' + str(style['fontSize']) + 'px')
    if style.get('align'):
        css.append('--text-align:' + style['align'])
    if style.get('fontWeight'):
        css.append('--text-weight:' + style['fontWeight'])
    if style.get('fontStyle'):
        css.append('--text-style:' + style['fontStyle'])
    parts = []
    position = 0
    for run in style.get('runs', []):
        start, end = run['start'], min(run['end'], len(text))
        if start < position or start >= end:
            continue
        parts.append(escape(text[position:start]))
        run_css = []
        if run.get('color'):
            run_css.append('color:' + run['color'])
        if run.get('font') in FONTS:
            run_css.append('--text-font:' + FONTS[run['font']][1])
        if run.get('fontSize'):
            run_css.append('--run-size:' + str(run['fontSize']) + 'px')
        if run.get('fontWeight'):
            run_css.append('--run-weight:' + run['fontWeight'])
        if run.get('fontStyle'):
            run_css.append('--run-style:' + run['fontStyle'])
        if run.get('href'):
            parts.append(format_html('<a class="text-color-run text-inline-link" href="{}" target="_blank" rel="noopener noreferrer" style="{}">{}</a>', run['href'], ';'.join(run_css), text[start:end]))
        else:
            parts.append(format_html('<span class="text-color-run" style="{}">{}</span>', ';'.join(run_css), text[start:end]))
        position = end
    parts.append(escape(text[position:]))
    return format_html('<span data-text-key="{}" data-text-align="{}" style="{}">{}</span>', key, style.get('align', ''), ';'.join(css),
                       format_html_join('', '{}', ((part,) for part in parts)))
