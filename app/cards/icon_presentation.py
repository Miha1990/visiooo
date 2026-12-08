from django.templatetags.static import static
from .button_icons import DEFAULTS, BRANDS, detect
from .models import LibraryIcon, ButtonIconAsset


def present(item,context,libraries,assets):
    from .button_builder import TYPES
    config={**DEFAULTS,**item['icon']}
    fallback=static('icons/'+TYPES.get(item['kind'], {'icon':'save' if item['kind']=='save' else 'link'})['icon']+'.svg')
    if not config['enabled'] or config['source']=='none':return {'enabled':False}
    detected,brand=detect(item)
    name=config['name'] if config['source']=='library' else detected
    if config['source']=='library':brand=next((color for icon,color in BRANDS.values() if icon==name),'#000000')
    cached=libraries.get(name)
    src=f'/button-icons/{name}.svg' if cached else fallback
    mono=cached.monochrome if cached else False
    original=False
    if config['source']=='custom':
        asset=assets.get(str(config['customAssetId']))
        if asset:
            card=context.get('card')
            src=f'/app/icon-assets/{asset.pk}' if context.get('preview') or not card else f'/c/{card.public_id}/icon-assets/{asset.pk}'
            if context.get('template_preview'):
                src=f'/app/templates/{context["template_preview"].pk}/icons/{asset.pk}'
            mono=asset.monochrome;original=config['colorMode']=='brand'
    color={'text':'currentColor','theme':'var(--accent,#2457db)','custom':config['color'],'brand':brand}.get(config['colorMode'],'currentColor')
    mask=mono and not original or config['effect']=='glass' and (mono or config['source']=='auto')
    size=config['size'];background=max(size,config['backgroundSize']) if config['backgroundShape']!='none' else size
    radius={'none':0,'circle':999,'square':0,'rounded':8}[config['backgroundShape']]
    return {'enabled':True,'src':src,'fallback':fallback,'mask':mask,'position':config['position'],'size':size,'background_shape':config['backgroundShape'],'effect':config['effect'],
            'style':f'--configured-icon-size:{size}px;--configured-icon-area:{background}px;--configured-icon-gap:{config["gap"]}px;--configured-icon-background-area:{config["backgroundSize"] if config["backgroundShape"]!="none" else 0}px',
            'icon_style':f'--icon-size:{size}px;--icon-area:{background}px;--icon-color:{color};--icon-bg:{config["backgroundColor"] or "transparent" if config["backgroundShape"]!="none" else "transparent"};--icon-radius:{radius}px',
            'name':name}


def resources(items):
    configured=[b for b in items if b.get('icon')]
    names={b['icon'].get('name') if b['icon'].get('source')=='library' else detect(b)[0] for b in configured}
    ids={b['icon'].get('customAssetId') for b in configured if b['icon'].get('customAssetId')}
    return LibraryIcon.objects.in_bulk(names),{str(a.pk):a for a in ButtonIconAsset.objects.filter(pk__in=ids)}
