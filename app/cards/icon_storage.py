from io import BytesIO
import re
import warnings
from xml.etree import ElementTree as ET
from PIL import Image, ImageOps
from django.core.exceptions import ValidationError

MAX_BYTES=512*1024
NS='http://www.w3.org/2000/svg'
TAGS={'svg','g','path','rect','circle','ellipse','line','polyline','polygon','defs','linearGradient','radialGradient','stop','clipPath','mask','use','title','desc'}
ATTRS={'viewBox','width','height','x','y','x1','x2','y1','y2','cx','cy','r','rx','ry','d','points','fill','stroke','stroke-width','stroke-linecap','stroke-linejoin','stroke-miterlimit','fill-rule','clip-rule','opacity','fill-opacity','stroke-opacity','transform','id','clip-path','mask','gradientUnits','gradientTransform','offset','stop-color','stop-opacity','maskUnits','maskContentUnits','preserveAspectRatio','vector-effect'}
STYLE_ATTRS={'fill','stroke','stroke-width','stroke-linecap','stroke-linejoin','stroke-miterlimit','fill-rule','clip-rule','opacity','fill-opacity','stroke-opacity','stop-color','stop-opacity','clip-path','mask','vector-effect'}


def sanitize(raw):
    if len(raw)>MAX_BYTES or b'\x00' in raw:raise ValidationError('SVG: до 512 КБ, без DTD и сущностей.')
    # Export comments and external document declarations are not artwork.
    # Remove them without fetching a DTD; internal subsets/entities stay forbidden.
    raw=raw.removeprefix(b'\xef\xbb\xbf')
    raw=re.sub(br'<!--.*?-->',b'',raw,flags=re.S)
    raw=re.sub(br'''<!DOCTYPE\s+svg\s+(?:PUBLIC\s+["'][^"'<>\[\]]+["']\s+|SYSTEM\s+)["'][^"'<>\[\]]+["']\s*>''',b'',raw,flags=re.I)
    if b'<!' in raw.upper():raise ValidationError('SVG: до 512 КБ, без DTD и сущностей.')
    raw=re.sub(br'^\s*<\?xml[^?]*\?>',b'',raw)
    try:root=ET.fromstring(raw)
    except (ET.ParseError,ValueError):raise ValidationError('Не удалось прочитать SVG.') from None
    if root.tag not in ('svg',f'{{{NS}}}svg') or len(list(root.iter()))>5000:raise ValidationError('Проверьте формат или сложность SVG.')
    stack=[(root,0)]
    while stack:
        node,depth=stack.pop()
        if depth>64:raise ValidationError('Слишком много вложенных элементов SVG.')
        stack.extend((child,depth+1) for child in node)
    def clean(node):
        for child in list(node):
            if child.tag.removeprefix('{'+NS+'}') not in TAGS:node.remove(child)
            else:clean(child)
        # Convert only supported presentation properties, then validate them like
        # regular attributes. Scripts, URLs and arbitrary CSS are never retained.
        for declaration in node.get('style','').split(';'):
            key,separator,value=declaration.partition(':')
            if separator and key.strip().lower() in STYLE_ATTRS:
                node.set(key.strip().lower(),re.sub(r'\s*!important\s*$','',value.strip(),flags=re.I))
        for key,value in list(node.attrib.items()):
            if key in ('href','{http://www.w3.org/1999/xlink}href'):
                if not re.fullmatch(r'#[A-Za-z_][A-Za-z0-9_-]{0,80}',value):del node.attrib[key]
            elif key not in ATTRS or len(value)>30000 or re.search(r'url\((?!#[A-Za-z_][A-Za-z0-9_-]*\))|javascript:|data:|https?:|[<>"\\]',value,re.I):del node.attrib[key]
            elif not re.fullmatch(r'[A-Za-z0-9_#.,+()\-\s%]*',value):del node.attrib[key]
        node.text=None;node.tail=None
    clean(root)
    if not any(n.tag.removeprefix('{'+NS+'}') in ('path','rect','circle','ellipse','line','polyline','polygon','use') for n in root.iter()):raise ValidationError('SVG не содержит видимой иконки.')
    root.set('xmlns',NS) if root.tag=='svg' else None
    if 'viewBox' not in root.attrib:
        dimensions=[root.get(key,'24') for key in ('width','height')]
        dimensions=[v.removesuffix('px') if re.fullmatch(r'[0-9]+(?:\.[0-9]+)?(?:px)?',v) else '24' for v in dimensions]
        root.set('viewBox','0 0 '+' '.join(dimensions))
    root.set('width','24');root.set('height','24')
    colors=set()
    def used_colors(node,fill='black',stroke='none'):
        fill=node.get('fill',fill);stroke=node.get('stroke',stroke)
        if node.tag.removeprefix('{'+NS+'}') in ('path','rect','circle','ellipse','line','polyline','polygon','use'):
            colors.update(v.lower() for v in (fill,stroke) if v.lower() not in ('none','transparent'))
        for child in node:used_colors(child,fill,stroke)
    used_colors(root)
    monochrome=len(colors)<=1 and not any(n.tag.endswith('Gradient') for n in root.iter())
    ET.register_namespace('',NS)
    return ET.tostring(root,encoding='utf-8'),monochrome


def normalize(upload):
    if upload.size>MAX_BYTES:raise ValidationError('Размер иконки — не больше 512 КБ.')
    raw=upload.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValidationError('Размер иконки — не больше 512 КБ.')
    if raw.removeprefix(b'\xef\xbb\xbf').lstrip().startswith(b'<'):
        data,mono=sanitize(raw);return data,'image/svg+xml',mono
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as source:
                if source.format not in ('PNG','WEBP') or source.width*source.height>1_000_000 or getattr(source,'n_frames',1)!=1:raise ValueError()
                source.load();image=ImageOps.exif_transpose(source).convert('RGBA');image.thumbnail((512,512))
                clean=Image.new('RGBA',image.size);clean.paste(image);out=BytesIO();clean.save(out,'WEBP',lossless=True)
                if out.tell()>MAX_BYTES:raise ValueError()
                return out.getvalue(),'image/webp',False
    except (OSError,ValueError,Image.DecompressionBombError,Image.DecompressionBombWarning):raise ValidationError('Загрузите статичный SVG, PNG или WebP до 512 КБ и 1 мегапикселя.') from None
