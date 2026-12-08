"""Validated icon settings and URL detection. Never accept a remote URL as an icon."""
from copy import deepcopy
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
from uuid import UUID
from django.core.exceptions import ValidationError

CATALOG = json.loads(Path(__file__).with_name('icon_catalog.json').read_text(encoding='utf-8'))
PREFIXES = frozenset(CATALOG['collections'])
DEFAULTS = {'enabled':True, 'source':'auto', 'name':'', 'colorMode':'text', 'color':'#263342', 'size':22,
            'position':'left', 'gap':8, 'backgroundColor':None, 'backgroundShape':'none', 'backgroundSize':32, 'customAssetId':None, 'effect':'none'}
BRANDS = {
    't.me':('simple-icons:telegram','#26A5E4'), 'telegram.me':('simple-icons:telegram','#26A5E4'),
    'wa.me':('simple-icons:whatsapp','#25D366'), 'whatsapp.com':('simple-icons:whatsapp','#25D366'),
    'instagram.com':('simple-icons:instagram','#E4405F'), 'vk.com':('fa6-brands:vk','#0077FF'), 'vk.ru':('fa6-brands:vk','#0077FF'),
    'youtube.com':('simple-icons:youtube','#FF0000'), 'youtu.be':('simple-icons:youtube','#FF0000'),
    'tiktok.com':('simple-icons:tiktok','#000000'), 'ok.ru':('fa6-brands:odnoklassniki','#EE8208'),
    'github.com':('simple-icons:github','#181717'), 'pinterest.com':('simple-icons:pinterest','#BD081C'),
    'linkedin.com':('fa6-brands:linkedin','#0A66C2'),
    'max.ru':('lucide:message-circle','#2457DB'), 'rutube.ru':('lucide:video','#263342'),
    'dzen.ru':('lucide:circle-dot','#263342'), 'avito.ru':('lucide:shopping-bag','#263342'),
    'wildberries.ru':('lucide:shopping-bag','#A73AFD'), 'ozon.ru':('lucide:shopping-cart','#005BFF')
}


def valid_name(value):
    return isinstance(value,str) and bool(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*:[a-z0-9]+(?:-[a-z0-9]+)*',value)) and value.split(':')[0] in PREFIXES and len(value)<=150


def detect(item):
    if item['kind'] == 'save': return 'lucide:contact-round','#263342'
    value=item.get('value','').strip()
    if item['kind'] in ('phone','other_phone') or value.lower().startswith('tel:'): return 'lucide:phone','#263342'
    if item['kind']=='email' or value.lower().startswith('mailto:'): return 'lucide:mail','#263342'
    if item['kind']=='file': return 'lucide:file-text','#263342'
    try:
        url=urlsplit(value if '://' in value else 'https://'+value)
        host=(url.hostname or '').lower().rstrip('.')
        if url.username or url.password:return 'lucide:link','#263342'
        for domain,result in BRANDS.items():
            if host==domain or host.endswith('.'+domain):return result
        if (host in ('yandex.ru','yandex.com','ya.ru') and url.path.startswith('/maps')) or host in ('maps.google.com','maps.app.goo.gl') or (host in ('google.com','www.google.com') and url.path.startswith('/maps')):
            return 'lucide:map-pin','#263342'
        if url.path.lower().endswith('.pdf'):return 'lucide:file-text','#263342'
    except ValueError: pass
    return 'lucide:globe','#263342'


def clean_icon(value):
    if not isinstance(value,dict) or set(value)-set(DEFAULTS): raise ValidationError('Проверьте настройки иконки.')
    result=deepcopy(value)
    for key,choices in {'source':('auto','library','custom','none'),'colorMode':('text','theme','brand','custom'),'position':('left','right','top','bottom','only'),'backgroundShape':('none','circle','square','rounded'),'effect':('none','glass')}.items():
        if key in value and value[key] not in choices: raise ValidationError('Недопустимая настройка иконки: '+key)
    if 'enabled' in value and type(value['enabled']) is not bool: raise ValidationError('Проверьте видимость иконки.')
    for key,lo,hi in [('size',12,48),('gap',0,24),('backgroundSize',16,80)]:
        if key in value and (type(value[key]) is not int or not lo<=value[key]<=hi): raise ValidationError('Недопустимый размер иконки.')
    for key in ('color','backgroundColor'):
        if key in value and not (key=='backgroundColor' and value[key] is None) and not (isinstance(value[key],str) and re.fullmatch(r'#[0-9a-fA-F]{6}',value[key])):
            raise ValidationError('Цвет иконки должен быть в формате #RRGGBB.')
    if value.get('name') and not valid_name(value['name']):raise ValidationError('Выберите иконку из разрешённой коллекции.')
    if value.get('source')=='library' and not valid_name(value.get('name')):raise ValidationError('Выберите иконку из библиотеки.')
    if value.get('customAssetId'):
        try: UUID(str(value['customAssetId']))
        except (ValueError,TypeError,AttributeError):raise ValidationError('Выберите загруженную иконку.') from None
    if value.get('source')=='custom' and not value.get('customAssetId'):raise ValidationError('Загрузите собственную иконку.')
    return result


def all_buttons(content):
    return [*content.get('buttons',[]), *content.get('daisy',{}).get('items',[]), *content.get('links',[]),
            *[{'kind':role,**value} for role,value in content.get('buttonSettings',{}).items()]]


def validate_icon_resources(content,workspace):
    from .models import LibraryIcon, ButtonIconAsset
    for item in all_buttons(content):
        icon=item.get('icon')
        if icon is None:continue
        clean_icon(icon)
        if icon.get('source')=='library' and not LibraryIcon.objects.filter(name=icon.get('name')).exists():
            raise ValidationError('Иконка ещё не загружена. Выберите её в библиотеке ещё раз.')
        if icon.get('source')=='custom':
            asset=ButtonIconAsset.objects.filter(pk=icon['customAssetId'],workspace=workspace).first() if workspace else None
            if asset is None:raise ValidationError('Собственная иконка недоступна в этом кабинете.')
            if not asset.monochrome and icon.get('colorMode','brand')!='brand':raise ValidationError('Это изображение нельзя перекрасить. Используйте исходные цвета.')
