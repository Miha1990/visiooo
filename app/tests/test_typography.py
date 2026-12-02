from copy import deepcopy
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import struct

from django.core.exceptions import ValidationError
from django.test import TestCase, SimpleTestCase, override_settings
from django.utils import timezone

from accounts.models import User
from billing.models import Subscription
from workspaces.models import Workspace, Membership
from cards.forms import CardForm
from cards.models import CardTemplate, Card, empty_content
from cards.designs import DEFAULT
from cards.services import create_card, publish_card
from cards.template_cards import start_editor, send_to_catalog
from cards.typography import render_text
from cards.validation import validate_content


class TextFormattingTests(SimpleTestCase):
    def content(self, style):
        content=empty_content()
        content.update(name='Я 😀адвокат', typography={'font':'golos','fields':{'name':style}})
        return content

    def test_safe_render_preserves_unicode_and_escapes_markup(self):
        content=self.content({'font':'lora','align':'justify','color':'#112233',
                              'runs':[{'start':2,'end':3,'color':'#ff0000'}]})
        validate_content(content)
        html=str(render_text(content,'name',content['name']))
        self.assertIn('<span class="text-color-run" style="color:#ff0000">😀</span>',html)
        self.assertIn('--text-align:justify',html)
        self.assertIn('--text-font:Lora,serif',html)
        content['name']='<script>alert(1)</script>'
        content['typography']['fields']['name'].pop('runs')
        self.assertNotIn('<script>',str(render_text(content,'name',content['name'])))
        self.assertIn('&lt;script&gt;',str(render_text(content,'name',content['name'])))

    def test_rejects_css_html_unknown_fonts_keys_and_invalid_ranges(self):
        invalid=[{'font':'https://evil.test/font.ttf'},{'align':'center;position:fixed'},
                 {'color':'red;display:none'},{'html':'<b>text</b>'},
                 {'runs':[{'start':0,'end':99,'color':'#112233'}]},
                 {'runs':[{'start':2,'end':2,'color':'#112233'}]},
                 {'runs':[{'start':0,'end':4,'color':'#112233'},{'start':3,'end':5,'color':'#abcdef'}]}]
        for style in invalid:
            with self.subTest(style=style),self.assertRaises(ValidationError):validate_content(self.content(style))
        content=self.content({})
        content['typography']['fields']={'__proto__':{'color':'#123456'}}
        with self.assertRaises(ValidationError):validate_content(content)

    def test_unformatted_old_cards_keep_existing_text_markup(self):
        self.assertEqual(str(render_text(empty_content(),'name','Имя')),'Имя')

    def test_selected_letters_allow_font_size_bold_and_italic_without_requiring_color(self):
        content=self.content({'fontWeight':'bold','fontStyle':'normal','runs':[
            {'start':2,'end':3,'fontWeight':'normal','fontStyle':'italic','fontSize':28,'font':'lora'}]})
        validate_content(content)
        html=str(render_text(content,'name',content['name']))
        self.assertIn('--text-weight:bold',html)
        self.assertIn('--run-size:28px;--run-weight:normal;--run-style:italic',html)
        self.assertIn('>😀</span>',html)
        for patch in ({'fontWeight':'900;display:none'}, {'fontStyle':'oblique;position:fixed'},
                      {'fontSize':73}, {'start':0,'end':2}):
            invalid=deepcopy(content)
            invalid['typography']['fields']['name']['runs']=[{'start':0,'end':2,**patch}]
            with self.subTest(patch=patch),self.assertRaises(ValidationError):validate_content(invalid)

    def test_vendored_fonts_include_licenses_checksums_and_cyrillic_glyphs(self):
        folder=Path(__file__).resolve().parents[1]/'static'/'fonts'
        manifest=json.loads((folder/'SOURCES.json').read_text(encoding='utf-8'))
        for item in manifest['files']:
            data=(folder/item['file']).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(),item['sha256'])
            if item['file'].endswith('.txt'):
                self.assertIn(b'SIL OPEN FONT LICENSE Version 1.1',data)
                continue
            count=struct.unpack_from('>H',data,4)[0]
            tables={}
            for i in range(count):
                tag,checksum,offset,length=struct.unpack_from('>4sIII',data,12+i*16)
                tables[tag]=offset
            cmap=tables[b'cmap'];covered=set()
            for i in range(struct.unpack_from('>H',data,cmap+2)[0]):
                platform,encoding,offset=struct.unpack_from('>HHI',data,cmap+4+i*8)
                table=cmap+offset;kind=struct.unpack_from('>H',data,table)[0]
                if kind==4:
                    n=struct.unpack_from('>H',data,table+6)[0]//2
                    ends=struct.unpack_from(f'>{n}H',data,table+14)
                    starts=struct.unpack_from(f'>{n}H',data,table+16+2*n)
                    for char in 'АяЁё':
                        if any(start<=ord(char)<=end for start,end in zip(starts,ends)):covered.add(char)
                if kind==12:
                    for group in range(struct.unpack_from('>I',data,table+12)[0]):
                        start,end,glyph=struct.unpack_from('>III',data,table+16+group*12)
                        covered.update(char for char in 'АяЁё' if start<=ord(char)<=end and glyph+ord(char)-start)
            self.assertEqual(covered,set('АяЁё'),item['file'])


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class TypographyFlowTests(TestCase):
    def setUp(self):
        self.user=User.objects.create_superuser('type@example.test','password')
        self.user.email_verified_at=timezone.now();self.user.save()
        workspace=Workspace.objects.create(owner=self.user)
        Membership.objects.create(user=self.user,workspace=workspace)
        Subscription.objects.create(workspace=workspace,status='active',paid_until=timezone.now()+timedelta(days=10))
        self.card=create_card(self.user)
        self.client.force_login(self.user)

    def test_save_publish_and_reload_all_alignment_choices_and_character_colors(self):
        for alignment in ['left','center','right','justify']:
            self.card.refresh_from_db()
            typography={'font':'montserrat','fields':{'name':{'font':'lora','align':alignment,
                'color':'#263342','runs':[{'start':0,'end':1,'color':'#aa1122'}]}}}
            payload={'name':'Адвокат','template':'classic','accent':'#2457db','draft_version':self.card.draft_version,
                     'typography_data':json.dumps(typography)}
            response=self.client.post(f'/app/cards/{self.card.pk}/edit',payload)
            self.assertEqual(response.status_code,303,response.content)
            self.card.refresh_from_db()
            self.assertEqual(self.card.draft['typography'],typography)
            publish_card(self.user,self.card.pk,self.card.draft_version)
            response=self.client.get(f'/c/{self.card.public_id}')
            self.assertContains(response,'data-card-font="montserrat"')
            self.assertContains(response,'--text-align:'+alignment)
            self.assertContains(response,'<span class="text-color-run" style="color:#aa1122">А</span>')
            self.assertContains(response,'card-typography.css')
        # Integrations omitting the new field preserve the saved formatting.
        self.card.refresh_from_db()
        payload.pop('typography_data');payload['draft_version']=self.card.draft_version
        self.client.post(f'/app/cards/{self.card.pk}/edit',payload)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['typography'],typography)

    def test_selected_text_formatting_survives_save_publication_and_reload(self):
        typography={'fields':{'name':{'fontSize':18,'fontWeight':'normal','runs':[
            {'start':2,'end':3,'fontSize':30,'fontWeight':'bold','fontStyle':'italic','color':'#123456'}]}}}
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',{
            'name':'Я 😀адвокат','template':'classic','accent':'#2457db',
            'draft_version':self.card.draft_version,'typography_data':json.dumps(typography)})
        self.assertEqual(response.status_code,303,response.content)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['typography'],typography)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        page=self.client.get(f'/c/{self.card.public_id}')
        self.assertContains(page,'--run-size:30px;--run-weight:bold;--run-style:italic')
        self.assertContains(page,'>😀</span>')

    def test_new_template_card_retains_name_and_style_ranges(self):
        item=CardTemplate.objects.create(name='Адвокат',draft=deepcopy(DEFAULT))
        card=start_editor(self.user,item)
        card.draft.update(name='Образец',buttons=[{'kind':'phone','label':'Звонок','value':''}],buttonLayout='tiles',
                          typography={'font':'oswald','fields':{'name':{'font':'lora','runs':[{'start':0,'end':7,'color':'#123456'}]},
                          'button.0':{'color':'#abcdef','runs':[{'start':0,'end':1,'color':'#aa1122'}]}}})
        card.save()
        send_to_catalog(self.user,card.pk,card.draft_version,{'name':'Адвокат','description':'','category':''})
        self.client.post('/app/templates',{'template_id':item.pk})
        card=Card.objects.filter(template__isnull=True).exclude(pk=self.card.pk).get()
        self.assertEqual(card.draft['typography']['font'],'oswald')
        self.assertEqual(card.draft['name'],'Образец')
        self.assertEqual(card.draft['typography']['fields']['name']['runs'],[{'start':0,'end':7,'color':'#123456'}])
        self.assertEqual(card.draft['typography']['fields']['button.0']['color'],'#abcdef')
        self.assertEqual(card.draft['typography']['fields']['button.0']['runs'][0]['end'],1)
        self.assertEqual(card.draft['buttons'][0]['value'],'')
