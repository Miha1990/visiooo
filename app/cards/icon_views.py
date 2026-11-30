import hashlib
import json
import uuid
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse, JsonResponse, FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST
from . import icon_api
from .button_icons import CATALOG, all_buttons
from .icon_storage import normalize
from .models import ButtonIconAsset, LibraryIcon, Asset
from .images import private_storage
from .services import own_card, workspace_for, public_card, active_subscription
from workspaces.models import Workspace


def limited(request,scope,limit=150):
    key=f'icons:{scope}:{request.user.pk}'
    cache.add(key,0,60)
    try:count=cache.incr(key)
    except ValueError:count=1
    if count>limit:return JsonResponse({'error':'Слишком много запросов. Повторите через минуту.'},status=429)


@login_required
@require_GET
def config(request):
    error=limited(request,'config')
    if error:return error
    try:info=icon_api.collections()
    except ValidationError:info={}
    return JsonResponse({'collections':[{'prefix':p,'name':info.get(p,{}).get('name',p),'license':info.get(p,{}).get('license',{}),'author':info.get(p,{}).get('author',{})} for p in CATALOG['collections']],
                         'categories':[{'id':r[0],'label':r[1]} for r in CATALOG['categories']], 'available':bool(info)})


@login_required
@require_GET
def search(request):
    error=limited(request,'search',60)
    if error:return error
    try:
        page=int(request.GET.get('page','0'))
        if not 0<=page<=100:raise ValueError()
        result=icon_api.search_icons(request.GET.get('q',''),request.GET.get('collection',''),request.GET.get('category','popular'),page)
        return JsonResponse(result)
    except ValueError:return JsonResponse({'error':'Проверьте номер страницы.'},status=422)
    except ValidationError as error:return JsonResponse({'error':' '.join(error.messages)},status=503)


@login_required
@require_GET
def resolve(request):
    error=limited(request,'resolve',300)
    if error:return error
    try:
        item=icon_api.ensure_icon(request.GET.get('name',''))
        return JsonResponse({'name':item.name,'url':f'/button-icons/{item.name}.svg','monochrome':item.monochrome,'license':item.license})
    except ValidationError as error:return JsonResponse({'error':' '.join(error.messages)},status=422)


def svg_response(svg):
    response=HttpResponse(svg,content_type='image/svg+xml')
    response['Content-Security-Policy']="default-src 'none'; sandbox"
    response['X-Content-Type-Options']='nosniff'
    response['Cache-Control']='public, max-age=604800, immutable'
    response['ETag']='"'+hashlib.sha256(svg.encode() if isinstance(svg,str) else svg).hexdigest()+'"'
    return response


@require_GET
def library(request,name):
    # Public requests never initiate a network fetch or trust a user-supplied URL.
    item=get_object_or_404(LibraryIcon,name=name)
    return svg_response(item.svg)


@login_required
@require_POST
def upload(request,pk):
    card=own_card(request.user,pk)
    error=limited(request,'upload',20)
    if error:return error
    saved=None;storage=private_storage()
    try:
        file=request.FILES.get('file')
        if not file:raise ValidationError('Выберите SVG, PNG или WebP.')
        data,mime,mono=normalize(file)
        with transaction.atomic():
            workspace=Workspace.objects.select_for_update().get(pk=card.workspace_id)
            used=(ButtonIconAsset.objects.filter(workspace=workspace).aggregate(n=Sum('bytes'))['n'] or 0)+(Asset.objects.filter(workspace=workspace).aggregate(n=Sum('bytes'))['n'] or 0)
            if ButtonIconAsset.objects.filter(workspace=workspace).count()>=100 or used+len(data)>(50 if active_subscription(workspace) else 10)*1024*1024:
                raise ValidationError('Недостаточно места для иконки или достигнут лимит 100 собственных иконок.')
            saved=storage.save(f'button-icons/{workspace.pk}/{uuid.uuid4().hex}'+('.svg' if mime=='image/svg+xml' else '.webp'),ContentFile(data))
            asset=ButtonIconAsset.objects.create(workspace=workspace,object_key=saved,mime=mime,bytes=len(data),monochrome=mono)
        return JsonResponse({'id':str(asset.pk),'url':f'/app/icon-assets/{asset.pk}','monochrome':mono},status=201)
    except ValidationError as error:
        if saved:storage.delete(saved)
        return JsonResponse({'error':' '.join(error.messages)},status=422)
    except Exception:
        if saved:storage.delete(saved)
        raise


def asset_response(asset,private=False):
    try:response=FileResponse(private_storage().open(asset.object_key,'rb'),content_type=asset.mime)
    except FileNotFoundError:raise Http404 from None
    response['X-Content-Type-Options']='nosniff'
    response['Content-Security-Policy']="default-src 'none'; sandbox"
    response['Cache-Control']='private, no-store' if private else 'public, max-age=300'
    return response


@login_required
@require_GET
def preview_asset(request,asset_id):
    asset=get_object_or_404(ButtonIconAsset,pk=asset_id)
    if asset.workspace.owner_id != request.user.pk:
        from .models import Card
        allowed = request.user.is_staff and request.user.has_perm('cards.change_cardtemplate')
        referenced = allowed and any(str(asset.pk) == str(button.get('icon', {}).get('customAssetId'))
            for card in Card.objects.filter(workspace=asset.workspace, template__isnull=False).select_related('template')
            for content in [card.draft, card.template.published_content] for button in all_buttons(content))
        if not referenced:
            raise Http404
    if request.GET.get('info')=='1':return JsonResponse({'id':str(asset.pk),'url':f'/app/icon-assets/{asset.pk}','monochrome':asset.monochrome})
    return asset_response(asset,True)


@require_GET
def public_asset(request,public_id,asset_id):
    card=public_card(public_id,workspace=getattr(request,'domain_workspace',None))
    if str(asset_id) not in {str(b.get('icon',{}).get('customAssetId')) for b in all_buttons(card.published_revision.content)}:raise Http404
    asset=get_object_or_404(ButtonIconAsset,pk=asset_id,workspace=card.workspace)
    # Require a fresh publication/access check on every request, even after unpublishing.
    response=asset_response(asset);response['Cache-Control']='no-store';return response
