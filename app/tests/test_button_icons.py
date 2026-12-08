import json
from copy import deepcopy
from io import BytesIO
from unittest.mock import patch
from PIL import Image
from django.core.cache import cache, caches
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client, SimpleTestCase
from accounts.models import User
from workspaces.models import Workspace, Membership
from cards import icon_api
from cards.button_icons import DEFAULTS, BRANDS, detect, clean_icon
from cards.icon_storage import sanitize, normalize, MAX_BYTES
from cards.models import LibraryIcon, ButtonIconAsset, CardTemplate
from cards.designs import DEFAULT
from cards.forms import CardForm
from cards.services import save_card, publish_card, create_card
from tests import test_visual_editor as fixtures

SVG=b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="currentColor" d="M0 0h24v24H0z"/></svg>'


class IconInputTests(SimpleTestCase):
    def test_url_detection_uses_hostname_and_supports_all_types(self):
        for host,(name,_) in BRANDS.items():
            self.assertEqual(detect({'kind':'link','value':'https://www.'+host+'/x'})[0],name)
        for value in ('https://t.me.evil.test/user','https://evil.test/t.me/user','https://t.me@evil.test/'):
            self.assertNotEqual(detect({'kind':'link','value':value})[0],'simple-icons:telegram')
        for value,name in [('tel:+123','lucide:phone'),('mailto:a@b.test','lucide:mail'),
                           ('https://yandex.ru/maps/1','lucide:map-pin'),('https://maps.app.goo.gl/abc','lucide:map-pin'),
                           ('https://example.test/a.PDF?download=1','lucide:file-text')]:
            self.assertEqual(detect({'kind':'link','value':value})[0],name)

    def test_icon_settings_reject_css_urls_and_invalid_types(self):
        for fields in ({'size':True},{'size':49},{'size':11},{'gap':25},{'backgroundSize':81},
                       {'name':'lucide:../../private'},{'name':'https://evil.test/a.svg'},
                       {'name':'unknown:star'},{'color':'red;display:none'},{'enabled':'yes'},
                       {'source':'custom'},{'source':'library'},{'unexpected':1},{'effect':'url(https://evil.test)'}):
            with self.subTest(fields=fields),self.assertRaises(ValidationError):clean_icon(fields)
        self.assertEqual(clean_icon(DEFAULTS),DEFAULTS)
        self.assertEqual(clean_icon({'source':'auto','effect':'glass'})['effect'],'glass')

    def test_svg_strips_scripts_events_external_resources_and_css(self):
        dirty=b'<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><script>alert(1)</script><foreignObject/><image href="https://evil.test"/><path d="M0 0h20v20z" onclick="alert(1)" style="fill:url(https://evil.test)" fill="url(https://evil.test)"/><use href="//evil.test/a"/></svg>'
        clean,_=sanitize(dirty)
        for forbidden in (b'script',b'onload',b'onclick',b'foreignObject',b'<image',b'evil.test',b'style='):
            self.assertNotIn(forbidden,clean)
        for dirty in (b'<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]><svg/>',b'<html/>',b'<svg><script/></svg>',b'a'*(MAX_BYTES+1),b'<svg>'+b'<g>'*70+b'<path d="M0 0h1v1z"/>'+b'</g>'*70+b'</svg>'):
            with self.assertRaises(ValidationError):sanitize(dirty)

    def test_svg_preserves_viewport_and_detects_multicolor(self):
        clean,mono=sanitize(b'<svg width="256" height="128"><path fill="red" d="M0 0h256v128z"/></svg>')
        self.assertIn(b'viewBox="0 0 256 128"',clean);self.assertTrue(mono)
        self.assertFalse(sanitize(b'<svg><path stroke="red" d="M0 0h10v10z"/></svg>')[1])
        self.assertFalse(sanitize(b'<svg><path fill="red" d="M0 0h10v10z"/><path fill="blue" d="M2 2h5v5z"/></svg>')[1])

    def test_svg_export_headers_and_bom_are_accepted_by_content(self):
        headers=[b'\xef\xbb\xbf', b'<!-- Exported by a vector editor -->\n',
                 b'<?xml version="1.0" encoding="UTF-8"?>\n<!-- Logo -->\n',
                 b'<?xml version="1.0"?><!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">']
        for header in headers:
            with self.subTest(header=header):
                data,mime,mono=normalize(SimpleUploadedFile('logo.svg',header+SVG,content_type='application/octet-stream'))
                self.assertEqual(mime,'image/svg+xml');self.assertTrue(mono)
                self.assertIn(b'<path',data);self.assertNotIn(b'<!',data)
        data,mime,_=normalize(SimpleUploadedFile('logo.svg',b'<s:svg xmlns:s="http://www.w3.org/2000/svg"><s:path d="M0 0h24v24z"/></s:svg>'))
        self.assertEqual(mime,'image/svg+xml');self.assertIn(b'<path',data)

    def test_svg_inline_export_styles_keep_paint_and_drop_active_content(self):
        data,mono=sanitize(b'<svg viewBox="0 0 24 24"><path d="M0 0h24v24z" style="fill:none;stroke:#123456;stroke-width:2;stroke-linecap:round!important;filter:url(https://evil.test/x)"/></svg>')
        for attribute in (b'fill="none"',b'stroke="#123456"',b'stroke-width="2"',b'stroke-linecap="round"'):
            self.assertIn(attribute,data)
        self.assertTrue(mono)
        for value in (b'style=',b'filter=',b'evil.test'):
            self.assertNotIn(value,data)
        for raw in (b'<!DOCTYPE svg SYSTEM "file:///x" [<!ENTITY x "expanded">]>'+SVG,
                    b'<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]>'+SVG,
                    b'<!ENTITY x "expanded">'+SVG):
            with self.assertRaises(ValidationError):sanitize(raw)

    def test_actual_file_type_raster_alpha_and_limits(self):
        out=BytesIO();Image.new('RGBA',(32,32),(255,0,0,80)).save(out,'PNG')
        data,mime,mono=normalize(SimpleUploadedFile('fake.svg',out.getvalue(),content_type='image/svg+xml'))
        self.assertEqual(mime,'image/webp');self.assertFalse(mono)
        with Image.open(BytesIO(data)) as image:self.assertEqual(image.getpixel((0,0))[3],80)
        for data in (b'<script>alert(1)</script>',b'GIF89a',b'a'*(MAX_BYTES+1)):
            with self.assertRaises(ValidationError):normalize(SimpleUploadedFile('fake.png',data,content_type='image/png'))


class ButtonIconTests(TestCase):
    def setUp(self):
        fixtures.VisualEditorTests.setUp(self);cache.clear();caches['content'].clear()

    def payload(self,buttons):
        self.card.refresh_from_db();form=CardForm.for_card(self.card)
        data={name:form[name].value() or '' for name in form.fields}
        data.update(builder_mode='tiles',button_items=json.dumps(buttons));return data

    def button(self,**icon):
        return {'kind':'link','label':'Telegram','value':'https://t.me/example','icon':{**DEFAULTS,**icon}}

    def save_buttons(self,buttons):
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',self.payload(buttons))
        self.assertEqual(response.status_code,303,response.content[:1000]);self.card.refresh_from_db()

    def test_library_cache_license_persistence_and_public_offline_render(self):
        with patch('cards.icon_api.request_api',side_effect=[SVG,{'lucide':{'name':'Lucide','license':{'title':'ISC','url':'https://lucide.dev/license'},'author':{'name':'Lucide contributors'}}}]):
            response=self.client.get('/app/icons/resolve',{'name':'lucide:star'})
        self.assertEqual(response.status_code,200)
        settings={'source':'library','name':'lucide:star','size':36,'colorMode':'custom','color':'#123456','position':'right','backgroundShape':'circle','backgroundColor':'#FFFFFF'}
        self.save_buttons([self.button(**settings)])
        saved=deepcopy(self.card.draft['buttons'][0]['icon'])
        self.assertEqual(json.loads(CardForm.for_card(self.card)['button_items'].value())[0]['icon'],saved)
        self.save_buttons([self.card.draft['buttons'][0]])
        self.assertEqual(self.card.draft['buttons'][0]['icon'],saved)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        with patch('cards.icon_api.request_api',side_effect=AssertionError('public card must not fetch upstream')):
            html=Client().get(f'/c/{self.card.public_id}')
            self.assertContains(html,'/button-icons/lucide:star.svg');self.assertContains(html,'data-icon-position="right"')
            self.assertContains(html,'--icon-color:#123456');self.assertContains(html,'--icon-size:36px')
            response=Client().get('/button-icons/lucide:star.svg');self.assertEqual(response.status_code,200)
            self.assertIn('immutable',response['Cache-Control']);self.assertIn('sandbox',response['Content-Security-Policy'])
            self.assertEqual(self.client.get('/app/icons/resolve',{'name':'lucide:star'}).status_code,200)
        self.assertEqual(LibraryIcon.objects.get(name='lucide:star').license['license']['title'],'ISC')

    def test_upload_ownership_publication_reference_and_unpublish(self):
        response=self.client.post(f'/app/cards/{self.card.pk}/icons/upload',{'file':SimpleUploadedFile('safe.svg',SVG)})
        self.assertEqual(response.status_code,201);meta=response.json();asset=ButtonIconAsset.objects.get(pk=meta['id'])
        self.assertEqual(asset.workspace,self.space)
        public=f'/c/{self.card.public_id}/icon-assets/{asset.pk}'
        self.assertEqual(Client().get(public).status_code,404)
        self.save_buttons([self.button(source='custom',customAssetId=meta['id'],position='only')])
        publish_card(self.user,self.card.pk,self.card.draft_version)
        response=Client().get(public);self.assertEqual(response.status_code,200)
        b''.join(response.streaming_content)
        self.assertContains(Client().get(f'/c/{self.card.public_id}'),public)
        self.card.status='draft';self.card.save(update_fields=['status'])
        self.assertEqual(Client().get(public).status_code,404)

    def test_exported_svg_upload_preview_save_and_publication(self):
        exported=(b'\xef\xbb\xbf<?xml version="1.0" encoding="UTF-8"?>\n<!-- Exported logo -->\n'
                  b'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">'
                  b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
                  b'<path d="M4 4L60 60" style="fill:none;stroke:#2457db;stroke-width:4"/></svg>')
        response=self.client.post(f'/app/cards/{self.card.pk}/icons/upload',{'file':SimpleUploadedFile('logo.svg',exported,content_type='image/svg+xml')})
        self.assertEqual(response.status_code,201,response.content)
        meta=response.json();preview=self.client.get(meta['url'])
        self.assertEqual(preview['Content-Type'],'image/svg+xml')
        clean=b''.join(preview.streaming_content)
        self.assertIn(b'stroke="#2457db"',clean);self.assertNotIn(b'<!',clean)
        self.save_buttons([self.button(source='custom',customAssetId=meta['id'],colorMode='brand')])
        publish_card(self.user,self.card.pk,self.card.draft_version)
        public=f'/c/{self.card.public_id}/icon-assets/{meta["id"]}'
        response=Client().get(public);self.assertEqual(response.status_code,200)
        self.assertEqual(b''.join(response.streaming_content),clean)
        self.assertContains(Client().get(f'/c/{self.card.public_id}'),public)

    def test_other_workspace_cannot_read_upload_or_reference_asset(self):
        meta=self.client.post(f'/app/cards/{self.card.pk}/icons/upload',{'file':SimpleUploadedFile('safe.svg',SVG)}).json()
        user=User.objects.create_user('othericons@example.test','Test-Icons-390!')
        space=Workspace.objects.create(owner=user);Membership.objects.create(user=user,workspace=space)
        card=create_card(user);client=Client();client.force_login(user)
        self.assertEqual(client.get(meta['url']).status_code,404)
        self.assertEqual(client.post(f'/app/cards/{self.card.pk}/icons/upload',{'file':SimpleUploadedFile('safe.svg',SVG)}).status_code,404)
        content={**card.draft,'buttons':[self.button(source='custom',customAssetId=meta['id'])],'buttonLayout':'tiles'}
        with self.assertRaises(ValidationError):save_card(user,card.pk,card.draft_version,content)
        self.assertEqual(Client().get('/app/icons/search').status_code,302)

    def test_raster_recolor_rejected_and_draft_assets_not_public(self):
        out=BytesIO();Image.new('RGB',(12,12),'red').save(out,'PNG')
        response=self.client.post(f'/app/cards/{self.card.pk}/icons/upload',{'file':SimpleUploadedFile('red.png',out.getvalue())})
        self.assertEqual(response.status_code,201);meta=response.json();self.assertFalse(meta['monochrome'])
        self.save_buttons([self.button(source='custom',customAssetId=meta['id'],colorMode='brand')])
        publish_card(self.user,self.card.pk,self.card.draft_version)
        icon=self.button(source='custom',customAssetId=meta['id'],colorMode='custom')
        with self.assertRaises(ValidationError):save_card(self.user,self.card.pk,self.card.draft_version,{**self.card.draft,'buttons':[icon]})
        extra=self.client.post(f'/app/cards/{self.card.pk}/icons/upload',{'file':SimpleUploadedFile('extra.svg',SVG)}).json()
        self.assertEqual(Client().get(f'/c/{self.card.public_id}/icon-assets/{extra["id"]}').status_code,404)

    def test_search_translation_deduplication_pagination_and_metadata_categories(self):
        def api(path,params=None,**kwargs):
            if path=='collection':return {'categories':{'Contact / Phone':['phone','phone-call']}}
            self.assertEqual(path,'search');self.assertIn(params['query'],('phone','call','handset','mail','contact'))
            return {'icons':['lucide:phone']+[f'lucide:test-{i}' for i in range(60)]}
        with patch('cards.icon_api.request_api',side_effect=api) as upstream:
            result=icon_api.search_icons('ТЕЛЕФОН','lucide','',0)
            self.assertEqual(len(result['icons']),48);self.assertTrue(result['more']);self.assertEqual(result['total'],61)
            self.assertEqual(len(icon_api.search_icons('телефон','lucide','',1)['icons']),13)
            self.assertEqual(upstream.call_count,3)
            result=icon_api.search_icons('','lucide','contact',0)
            self.assertEqual(result['icons'][:2],['lucide:phone','lucide:phone-call'])

    def test_bad_names_and_uncached_public_paths_never_fetch(self):
        with patch('cards.icon_api.request_api',side_effect=AssertionError('unexpected upstream')):
            for name in ('evil:star','lucide:../../a','https://evil.test/a.svg'):
                self.assertEqual(self.client.get('/app/icons/resolve',{'name':name}).status_code,422)
            self.assertEqual(Client().get('/button-icons/lucide:uncached.svg').status_code,404)

    def test_throttle_and_api_failure_keep_editor_available(self):
        cache.set(f'icons:search:{self.user.pk}',60,60)
        self.assertEqual(self.client.get('/app/icons/search').status_code,429)
        with patch('cards.icon_api.collections',side_effect=ValidationError('offline')):
            response=self.client.get('/app/icons/config');self.assertEqual(response.status_code,200)
            self.assertFalse(response.json()['available']);self.assertEqual(len(response.json()['collections']),10)

    def test_none_and_legacy_buttons_preserved_with_template_change(self):
        legacy={'kind':'phone','label':'Phone','value':'+79289091817'}
        self.save_buttons([legacy,self.button(source='none')])
        self.assertNotIn('icon',self.card.draft['buttons'][0])
        item=CardTemplate.objects.create(name='Icon test template',draft=deepcopy(DEFAULT),published=deepcopy(DEFAULT),status='published',published_version=1)
        before=deepcopy(self.card.draft['buttons'])
        response=self.client.post(f'/app/cards/{self.card.pk}/templates',{'template_id':str(item.pk),'draft_version':self.card.draft_version})
        self.assertEqual(response.status_code,303);self.card.refresh_from_db();self.assertEqual(self.card.draft['buttons'],before)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        html=Client().get(f'/c/{self.card.public_id}').content.decode()
        self.assertIn('icons/phone.',html);self.assertNotIn('/button-icons/',html)

    def test_theme_color_tracks_card_palette_and_keeps_icon_settings(self):
        LibraryIcon.objects.create(name='lucide:star',svg=SVG.decode(),monochrome=True)
        self.save_buttons([self.button(source='library',name='lucide:star',colorMode='theme'),
                           {**self.button(source='library',name='lucide:star',colorMode='theme'),'label':'Second'}])
        icons=deepcopy(self.card.draft['buttons'])
        for accent in ('#315948','#683db0'):
            save_card(self.user,self.card.pk,self.card.draft_version,{**self.card.draft,'accent':accent})
            self.card.refresh_from_db();publish_card(self.user,self.card.pk,self.card.draft_version)
            html=Client().get(f'/c/{self.card.public_id}')
            self.assertContains(html,'--icon-color:var(--accent,#2457db)',count=2)
            self.assertContains(html,'--accent:'+accent)
            self.assertEqual(self.card.draft['buttons'],icons)
        reopened=json.loads(CardForm.for_card(self.card)['button_items'].value())
        self.assertTrue(all(item['icon']['colorMode']=='theme' for item in reopened))
