"""Shared, bounded button appearance for cards and template drafts."""
from copy import deepcopy
import re
from django.core.exceptions import ValidationError


def clean_style(value):
    if not isinstance(value, dict) or set(value)-{'variant','backgroundColor','textColor','borderColor','borderWidth','radius','padding','shadow'}:
        raise ValidationError('Проверьте оформление кнопки.')
    if value.get('variant', 'filled') not in ('filled', 'outline', 'plain'):
        raise ValidationError('Выберите вид кнопки.')
    for key in ('backgroundColor','textColor','borderColor'):
        if key in value and not (isinstance(value[key], str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value[key])):
            raise ValidationError('Цвет кнопки должен быть в формате #RRGGBB.')
    for key, maximum in [('borderWidth',8),('radius',180),('padding',40)]:
        if key in value and (type(value[key]) is not int or not 0 <= value[key] <= maximum):
            raise ValidationError('Недопустимый размер оформления кнопки.')
    if 'shadow' in value and type(value['shadow']) is not bool:
        raise ValidationError('Проверьте тень кнопки.')
    return deepcopy(value)


def style_css(value):
    clean_style(value)
    names = {'backgroundColor':'background','textColor':'text','borderColor':'border','borderWidth':'border-width','radius':'radius','padding':'padding'}
    parts = [f'--custom-button-{names[key]}:{item}' + ('px' if key in ('borderWidth','radius','padding') else '') for key,item in value.items() if key in names]
    if 'shadow' in value:
        parts.append('--custom-button-shadow:' + ('0 4px 16px #0002' if value['shadow'] else 'none'))
    return ';'.join(parts)
