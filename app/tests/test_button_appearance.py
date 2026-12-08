from copy import deepcopy
import json
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, SimpleTestCase, Client
from django.utils import timezone
from cards.button_builder import clean_buttons
from cards.forms import CardForm
from cards.models import LibraryIcon, Card, CardTemplate, ButtonIconAsset
from cards.services import publish_card
from cards.validation import VALIDATOR
from tests import test_visual_editor as fixtures
from tests import test_flexible_templates as template_fixtures
SVG = template_fixtures.SVG


STYLE = {'variant':'outline','backgroundColor':'#ffffff','textColor':'#123456','borderColor':'#654321',
         'borderWidth':2,'radius':24,'padding':16,'shadow':True}
ICON = {'source':'library','name':'lucide:scale','colorMode':'theme','position':'top','size':30}


class ButtonStyleValidationTests(SimpleTestCase):
    def test_style_is_bounded_and_cannot_contain_css_or_urls(self):
        base = {'kind':'phone','label':'Звонок','value':'+79289091817','style':STYLE}
        self.assertEqual(clean_buttons([base])[0]['style'], STYLE)
        glass={'variant':'glass','glassOpacity':24,'glassBlur':18}
        self.assertEqual(clean_buttons([{**base,'style':glass}])[0]['style'],glass)
        for style in ({'radius':181}, {'padding':-1}, {'borderWidth':True}, {'shadow':'yes'},
                      {'textColor':'red;position:fixed'}, {'backgroundImage':'url(https://example.test)'}, {'variant':'custom'},
                      {'glassOpacity':101},{'glassBlur':-1},{'glassBlur':41},{'glassOpacity':True},{'glassBlur':'blur(8px)'},
                      {'backgroundOpacity':-1},{'backgroundOpacity':101},{'backgroundOpacity':True},{'backgroundOpacity':'50'}):
            with self.subTest(style=style), self.assertRaises(ValidationError):
                clean_buttons([{**base,'style':style}])
        content={'schemaVersion':1,'name':'Анна','template':'classic','accent':'#2457db','links':[]}
        for settings in ({'unknown':{}}, {'save':{'label':'x'*81}}, {'save':{'style':{'radius':181}}}):
            self.assertTrue(list(VALIDATOR.iter_errors({**content,'buttonSettings':settings})))


class ActionButtonTests(TestCase):
    setUp = fixtures.VisualEditorTests.setUp

    def payload(self, settings):
        form = CardForm.for_card(self.card)
        data = {name:form[name].value() or '' for name in form.fields}
        data.update(button_settings=json.dumps(settings), builder_mode='tiles', button_items=json.dumps([
            {'kind':'phone','label':'Позвонить','value':'+79289091817','style':STYLE}]))
        return data

    def test_glass_button_and_icon_survive_save_reload_and_publication(self):
        style={'variant':'glass','glassOpacity':24,'glassBlur':18,'backgroundOpacity':45}
        icon={'source':'auto','effect':'glass','colorMode':'text','size':30}
        data=self.payload({'save':{'style':style,'icon':icon}})
        data['button_items']=json.dumps([{'kind':'phone','label':'Позвонить','value':'+79289091817','style':style,'icon':icon}])
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit',data).status_code,303)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['buttons'][0]['style'],style)
        self.assertEqual(self.card.draft['buttons'][0]['icon'],icon)
        self.assertEqual(json.loads(CardForm.for_card(self.card)['button_settings'].value())['save']['style'],style)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        page=Client().get(f'/c/{self.card.public_id}')
        for text in ('data-button-variant="glass"','--custom-button-glass-opacity:24%','--custom-button-glass-blur:18px',
                     'data-icon-effect="glass"','button-icon-glyph','tel:+79289091817','data-background-opacity="45"'):
            self.assertContains(page,text)

    def test_save_reload_publish_and_native_actions_keep_their_behavior(self):
        LibraryIcon.objects.create(name='lucide:scale', svg=SVG.decode(), monochrome=True)
        settings={'save':{'label':'Мои контакты','icon':ICON,'style':STYLE}, 'primary':{'icon':{**ICON,'position':'bottom'},'style':STYLE}}
        data=self.payload(settings)
        data.update(action_kind='message',action_label='Написать',action_target='https://t.me/lawyer_test')
        response=self.client.post(f'/app/cards/{self.card.pk}/edit', data)
        self.assertEqual(response.status_code,303,response.content)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['buttonSettings'],settings)
        self.assertEqual(json.loads(CardForm.for_card(self.card)['button_settings'].value()),settings)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        response=Client().get(f'/c/{self.card.public_id}')
        for text in ('Мои контакты','data-icon-position="top"','data-icon-position="bottom"','data-custom-button="true"', '--custom-button-radius:24px',
                     '/button-icons/lucide:scale.svg', f'/c/{self.card.public_id}/contact.vcf', 'tel:+79289091817'):
            self.assertContains(response,text)
        self.assertEqual(Client().get(f'/c/{self.card.public_id}/contact.vcf').status_code,200)
        data=self.payload({});data.pop('button_settings')
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit',data).status_code,303)
        self.card.refresh_from_db();self.assertEqual(self.card.draft['buttonSettings'],settings)

    def test_blank_save_label_is_icon_only_and_unsafe_settings_are_rejected(self):
        LibraryIcon.objects.create(name='lucide:scale', svg=SVG.decode(), monochrome=True)
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',self.payload({'save':{'label':'','icon':ICON}}))
        self.assertEqual(response.status_code,303)
        self.card.refresh_from_db();publish_card(self.user,self.card.pk,self.card.draft_version)
        response=Client().get(f'/c/{self.card.public_id}')
        self.assertContains(response,'data-save-label data-design-label="saveLabel" hidden')
        self.assertContains(response,'aria-label="Сохранить контакт"')
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',self.payload({'save':{'style':{'radius':9999}}}))
        self.assertEqual(response.status_code,422)


class TemplateButtonTests(TestCase):
    setUp=template_fixtures.FlexibleTemplateTests.setUp
    metadata=template_fixtures.FlexibleTemplateTests.metadata
    send=template_fixtures.FlexibleTemplateTests.send
    customer=template_fixtures.FlexibleTemplateTests.customer

    def test_glass_appearance_is_preserved_in_customer_copy(self):
        style={'variant':'glass','glassOpacity':12,'glassBlur':20,'backgroundOpacity':70}
        icon={'source':'auto','effect':'glass'}
        self.card.draft['buttons']=[{'kind':'phone','label':'Звонок','value':'','style':style,'icon':icon}]
        self.card.draft['buttonLayout']='tiles'
        self.card.save();self.send();user,workspace=self.customer()
        self.client.post('/app/templates',{'template_id':self.item.pk})
        copied=Card.objects.get(workspace=workspace).draft['buttons'][0]
        self.assertEqual(copied['style'],style)
        self.assertEqual(copied['icon'],icon)

    def test_custom_action_icon_is_copied_to_customer_and_served_only_when_referenced(self):
        response=self.client.post(f'/app/cards/{self.card.pk}/icons/upload',{'file':SimpleUploadedFile('scale.svg',SVG)})
        self.assertEqual(response.status_code,201)
        original=response.json()['id']
        self.card.draft['buttonSettings']={'save':{'icon':{'source':'custom','customAssetId':original,'colorMode':'theme'},'style':STYLE}}
        self.card.save();self.send();user,workspace=self.customer()
        self.client.post('/app/templates',{'template_id':self.item.pk})
        card=Card.objects.get(workspace=workspace)
        copied=card.draft['buttonSettings']['save']['icon']['customAssetId']
        self.assertNotEqual(copied,original)
        self.assertEqual(ButtonIconAsset.objects.get(pk=copied).workspace,workspace)
        user.email_verified_at=timezone.now();user.save()
        publish_card(user,card.pk,card.draft_version)
        public=Client()
        response=public.get(f'/c/{card.public_id}/icon-assets/{copied}')
        self.assertEqual(response.status_code,200)
        # Exhaust the test client's streaming wrapper so it closes resources
        # without closing PostgreSQL's surrounding TestCase transaction.
        self.assertTrue(b''.join(response.streaming_content))
        self.assertEqual(public.get(f'/c/{card.public_id}/icon-assets/{original}').status_code,404)

    def test_action_styles_and_icons_are_inherited_as_an_independent_snapshot(self):
        LibraryIcon.objects.create(name='lucide:scale',svg=SVG.decode(),monochrome=True)
        settings={'save':{'label':'Сохранить адвоката','icon':ICON,'style':STYLE}}
        self.card.draft['buttonSettings']=deepcopy(settings);self.card.save()
        self.send();user,workspace=self.customer()
        response=self.client.post('/app/templates',{'template_id':self.item.pk})
        self.assertEqual(response.status_code,303)
        card=Card.objects.get(workspace=workspace)
        self.assertEqual(card.draft['buttonSettings'],settings)
        page=self.client.get(f'/app/cards/{card.pk}/edit')
        for text in ('card-action-buttons.js','button-appearance.js','Сохранить адвоката','data-template-mode="false"'):
            self.assertContains(page,text)
        self.card.draft['buttonSettings']['save']['label']='Другая';self.card.save()
        card.refresh_from_db();self.assertEqual(card.draft['buttonSettings'],settings)

    def test_old_template_opens_the_same_editor_without_legacy_controls(self):
        item=CardTemplate.objects.create(name='Старый',draft=self.item.draft)
        response=self.client.get(f'/control/templates/{item.pk}')
        self.assertContains(response,'Открыть редактор визитки')
        self.assertNotContains(response,'design-editor.js')
        self.assertFalse(Card.objects.filter(template=item).exists())
        response=self.client.post(f'/control/templates/{item.pk}/flexible')
        self.assertEqual(response.status_code,303)
        card=Card.objects.get(template=item)
        response=self.client.get(f'/control/templates/{item.pk}')
        self.assertEqual(response.status_code,303)
        self.assertEqual(response['Location'],f'/app/cards/{card.pk}/edit')
