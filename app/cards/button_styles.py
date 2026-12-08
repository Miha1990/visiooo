"""Shared, bounded button appearance for cards and template drafts."""
from copy import deepcopy
import re
from django.core.exceptions import ValidationError


def clean_style(value):
    if not isinstance(value, dict) or set(value)-{'variant','backgroundColor','textColor','borderColor','borderWidth','radius','padding','shadow','fontSize','textWrap','glassOpacity','glassBlur','backgroundOpacity'}:
        raise ValidationError('Проверьте оформление кнопки.')
    if value.get('variant', 'filled') not in ('filled', 'outline', 'plain', 'glass'):
        raise ValidationError('Выберите вид кнопки.')
    for key in ('backgroundColor','textColor','borderColor'):
        if key in value and not (isinstance(value[key], str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value[key])):
            raise ValidationError('Цвет кнопки должен быть в формате #RRGGBB.')
    for key, minimum, maximum in [('borderWidth',0,8),('radius',0,180),('padding',0,40),('fontSize',8,48),('glassOpacity',0,100),('glassBlur',0,40),('backgroundOpacity',0,100)]:
        if key in value and (type(value[key]) is not int or not minimum <= value[key] <= maximum):
            raise ValidationError('Недопустимый размер оформления кнопки.')
    if value.get('textWrap', 'auto') not in ('auto','nowrap','wrap'):
        raise ValidationError('Выберите перенос текста кнопки.')
    if 'shadow' in value and type(value['shadow']) is not bool:
        raise ValidationError('Проверьте тень кнопки.')
    return deepcopy(value)


def style_css(value):
    clean_style(value)
    names = {'backgroundColor':'background','textColor':'text','borderColor':'border','borderWidth':'border-width','radius':'radius','padding':'padding','fontSize':'font-size','glassOpacity':'glass-opacity','glassBlur':'glass-blur'}
    parts = [f'--custom-button-{names[key]}:{item}' + ('px' if key in ('borderWidth','radius','padding','fontSize','glassBlur') else '%' if key=='glassOpacity' else '') for key,item in value.items() if key in names]
    if 'shadow' in value:
        parts.append('--custom-button-shadow:' + ('0 4px 16px #0002' if value['shadow'] else 'none'))
    return ';'.join(parts)
