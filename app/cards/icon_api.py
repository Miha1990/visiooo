"""Access only the configured, self-hosted Iconify service; persistent cache serves public cards."""
import hashlib
import json
import re
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from xml.etree import ElementTree as ET
from django.conf import settings
from config import content_cache as cache
from django.core.exceptions import ValidationError
from .button_icons import CATALOG, PREFIXES, valid_name
from .icon_storage import sanitize
from .models import LibraryIcon


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def request_api(path,params=None,svg=False):
    base=settings.ICONIFY_API_URL.rstrip('/')
    parsed=urlsplit(base)
    if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password:raise ValidationError('Сервер иконок не настроен.')
    request=Request(base+'/'+path+('?' + urlencode(params) if params else ''),headers={'Accept':'image/svg+xml' if svg else 'application/json','User-Agent':'Visiooo/1.0'})
    try:
        with build_opener(NoRedirect()).open(request,timeout=5) as response:
            raw=response.read(2_000_001)
        if len(raw)>2_000_000:raise ValueError()
        return raw if svg else json.loads(raw)
    except (OSError,ValueError):raise ValidationError('Библиотека иконок временно недоступна. Сохранённые иконки продолжают работать.') from None


def collections():
    key='iconify-collections-v1';data=cache.get(key)
    if data is None:
        data=request_api('collections',{'prefixes':','.join(CATALOG['collections'])})
        data={k:v for k,v in data.items() if k in PREFIXES};cache.set(key,data,3600)
    return data


def ensure_icon(name):
    if not valid_name(name):raise ValidationError('Недопустимый идентификатор иконки.')
    item=LibraryIcon.objects.filter(name=name).first()
    if item:return item
    prefix,icon=name.split(':')
    svg,mono=sanitize(request_api(f'{prefix}/{icon}.svg',svg=True))
    info=collections().get(prefix,{})
    attribution={key:info.get(key) for key in ('name','author','license') if info.get(key)}
    root=ET.fromstring(svg)
    metadata=ET.SubElement(root,'{http://www.w3.org/2000/svg}metadata')
    metadata.text=json.dumps({**attribution,'icon':name,'changes':'Sanitised SVG rendition by Visiooo',
                              'licenseText':'/static/icon-licenses/'+prefix+'.txt'},ensure_ascii=False)
    item,_=LibraryIcon.objects.get_or_create(name=name,defaults={'svg':ET.tostring(root,encoding='unicode'),'monochrome':mono,'license':attribution})
    return item


def category_icons(prefix,terms):
    """Use each collection's curated categories as well as our search dictionary."""
    key='iconify-category-metadata:'+prefix
    categories=cache.get(key)
    if categories is None:
        categories=request_api('collection',{'prefix':prefix}).get('categories',{})
        cache.set(key,categories,3600)
    return [prefix+':'+name for label,names in categories.items()
            if any(term in label.lower() for term in terms) for name in names
            if valid_name(prefix+':'+name)]


def search_icons(query,prefix,category,page):
    if prefix and prefix not in PREFIXES:raise ValidationError('Выберите коллекцию из списка.')
    query=' '.join(query.lower().split())[:100]
    terms=[]
    for word in query.split():
        found=False
        for words,english in CATALOG['synonyms'].items():
            if word in words.split():terms.extend(english.split());found=True
        if not found:terms.append(word)
    if not terms:
        terms=next((row[2].split() for row in CATALOG['categories'] if row[0]==category),['star','home','phone'])
    terms=list(dict.fromkeys(terms))[:4]
    key='iconify-search:'+hashlib.sha256(json.dumps([terms,prefix,category]).encode()).hexdigest()
    results=cache.get(key)
    if results is None:
        results=[]
        if not query and category:
            for collection in ([prefix] if prefix else CATALOG['collections']):
                results.extend(category_icons(collection,terms))
        for term in terms:
            data=request_api('search',{'query':term,'prefixes':prefix or ','.join(CATALOG['collections']),'limit':999})
            results.extend(n for n in data.get('icons',[]) if valid_name(n))
        results=list(dict.fromkeys(results))
        cache.set(key,results,600)
    offset=page*48
    return {'icons':results[offset:offset+48],'more':offset+48<len(results),'total':len(results)}
