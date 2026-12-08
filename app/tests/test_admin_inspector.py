from copy import deepcopy
import json
from django.test import TestCase, SimpleTestCase
from cards.forms import CardForm
from cards.models import Card, LibraryIcon
from cards.validation import VALIDATOR
from tests import test_flexible_templates as fixtures


LAYOUT={'containers':{'contacts':{'mode':'grid','columns':3,'gap':8},'body':{'mode':'column','gap':12}},
        'blocks':{'bio':{'widthMode':'fill','offsetX':5,'offsetY':12}},
        'buttons':{'0':{'widthMode':'fill','span':1,'shape':'square'}}}


class AdminInspectorTests(TestCase):
    setUp=fixtures.FlexibleTemplateTests.setUp
    metadata=fixtures.FlexibleTemplateTests.metadata
    send=fixtures.FlexibleTemplateTests.send
    customer=fixtures.FlexibleTemplateTests.customer

    def test_inspector_is_enabled_for_administrator_and_not_for_customer(self):
        page=self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertContains(page,'data-admin-editor="true"')
        self.assertContains(page,'admin-card-inspector.js')
        self.assertContains(page,'admin-card-workspace.js')
        self.assertContains(page,'admin-card-workspace.css')
        user,workspace=self.customer()
        from cards.services import create_card
        card=create_card(user)
        page=self.client.get(f'/app/cards/{card.pk}/edit')
        self.assertContains(page,'data-admin-editor="false"')
        self.assertNotContains(page,'admin-card-inspector.js')
        self.assertNotContains(page,'admin-card-workspace.js')
        self.assertContains(page,'card-responsive.js')

    def test_grid_text_and_block_icons_survive_save_and_template_copy(self):
        LibraryIcon.objects.create(name='lucide:scale',svg=fixtures.SVG.decode(),monochrome=True)
        settings={'identity':{'icon':{'source':'library','name':'lucide:scale','colorMode':'theme','position':'bottom','size':32}}}
        typography={'fields':{'name':{'font':'lora','fontSize':24,'color':'#123456'}}}
        layout=deepcopy(LAYOUT)
        layout['blocks']['bio']['style']={'backgroundColor':'#efefef','radius':18,'padding':16}
        form=CardForm.for_card(self.card)
        data={name:form[name].value() or '' for name in form.fields}
        data.update(layout_data=json.dumps(layout),typography_data=json.dumps(typography),button_settings=json.dumps(settings),
                    builder_mode='tiles',button_items=json.dumps([{'kind':'phone','label':'Звонок','value':'+79289091817'}]))
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',data)
        self.assertEqual(response.status_code,303,response.content)
        self.card.refresh_from_db();self.assertEqual(self.card.draft['layout'],layout)
        page=self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertContains(page,'--text-size:24px');self.assertContains(page,'data-icon-for="identity"')
        self.assertContains(page,'data-icon-position="bottom"')
        self.assertContains(page,'--configured-icon-size:32px')
        self.send();user,workspace=self.customer()
        self.client.post('/app/templates',{'template_id':self.item.pk})
        card=Card.objects.get(workspace=workspace)
        self.assertEqual(card.draft['layout'],layout)
        self.assertEqual(card.draft['buttonSettings'],settings)
        self.assertEqual(card.draft['typography']['fields']['name']['fontSize'],24)


class InspectorSchemaTests(SimpleTestCase):
    def test_responsive_constraints_are_bounded(self):
        base={'schemaVersion':1,'name':'Анна','template':'classic','accent':'#2457db','links':[]}
        self.assertFalse(list(VALIDATOR.iter_errors({**base,'layout':LAYOUT})))
        for layout in ({'containers':{'contacts':{'mode':'grid','columns':7}}},
                       {'containers':{'body':{'mode':'absolute'}}},
                       {'blocks':{'bio':{'offsetX':51}}}, {'buttons':{'0':{'widthPx':1201}}},
                       {'blocks':{'bio':{'offsetY':'20px'}}}):
            self.assertTrue(list(VALIDATOR.iter_errors({**base,'layout':layout})))
        for size in (7,73,'20px'):
            self.assertTrue(list(VALIDATOR.iter_errors({**base,'typography':{'fields':{'name':{'fontSize':size}}}})))
