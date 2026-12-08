import json
from copy import deepcopy
from django.test import SimpleTestCase, TestCase, Client
from cards.validation import VALIDATOR
from cards.forms import CardForm
from cards.services import save_card, publish_card
from tests import test_visual_editor as fixtures


def sizes():
    return {'order':['cover','avatar','identity','bio','save','contacts','carousel','daisy'], 'buttonOrder':[2,0,1], 'avatarOverlap':60, 'avatarX':30, 'avatarWidth':137,
            'blocks':{'identity':{'width':100,'height':0},'carousel':{'width':100,'height':240}},
            'buttons':{str(i):{'width':25,'shape':'square','radius':12} for i in range(4)},
            'carousel':{'visible':1,'height':240,'fit':'contain','aspect':'custom'}}


class LayoutSchemaTests(SimpleTestCase):
    def test_photo_appearance_accepts_only_supported_presets(self):
        base={'schemaVersion':1,'name':'Анна','template':'classic','accent':'#2457db','links':[]}
        for value in ('plain','circle-shadow'):
            self.assertFalse(list(VALIDATOR.iter_errors({**base,'layout':{'elements':{'item-1234abcd':{'photoStyle':value}}}})))
        self.assertTrue(list(VALIDATOR.iter_errors({**base,'layout':{'elements':{'item-1234abcd':{'photoStyle':'arbitrary-css'}}}})))

    def test_rejects_arbitrary_css_coordinates_and_unbounded_sizes(self):
        base={'schemaVersion':1,'name':'Анна','template':'classic','accent':'#2457db','links':[]}
        self.assertFalse(list(VALIDATOR.iter_errors({**base,'layout':sizes()})))
        for layout in ({'blocks':{'identity':{'width':900}}}, {'blocks':{'identity':{'height':-1}}},
                       {'blocks':{'identity':{'position':'absolute'}}}, {'blocks':{'unknown':{'width':50}}},
                       {'buttons':{'30':{'width':50}}}, {'carousel':{'visible':100}}, {'carousel':{'fit':'url(javascript:1)'}},
                       {'order':['bio','bio']}, {'order':['unknown']}, {'buttonOrder':[0,0]}, {'buttonOrder':[30]},
                       {'avatarOverlap':-1}, {'avatarOverlap':101}, {'avatarOverlap':'50px'}, {'avatarX':-1}, {'avatarX':101}, {'avatarX':'left'},
                       {'avatarWidth':0}, {'avatarWidth':721}, {'avatarWidth':'120px'}):
            self.assertTrue(list(VALIDATOR.iter_errors({**base,'layout':layout})),layout)


class ResponsiveLayoutTests(TestCase):
    setUp=fixtures.VisualEditorTests.setUp

    def data(self,**values):
        return {'draft_version':self.card.draft_version,'name':'Анна','template':'classic','accent':'#2457db',
                'builder_mode':'tiles','button_items':json.dumps([{'kind':'phone','label':'Позвонить','value':'89289091817'}]),
                'layout_data':json.dumps(sizes()),'daisy_data':json.dumps({'label':'Связаться','items':[
                    {'kind':'telegram','label':'Личный Telegram','value':'@anna'},
                    {'kind':'email','label':'Почта','value':'anna@example.test'}]}),**values}

    def test_integer_cell_sizes_and_positions_survive_save_reload_and_publish(self):
        layout={'containers':{'contacts':{'mode':'cells'}},'buttonOrder':[1,0],
                'buttons':{'0':{'shape':'circle','iconSize':24,'cells':{'width':2,'height':1,'column':0,'row':0}},
                           '1':{'shape':'rounded','cells':{'width':1,'height':2,'column':2,'row':0}}}}
        buttons=[{'kind':'telegram','label':f'Tile {i}','value':f'https://t.me/example_{i}'} for i in range(2)]
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',self.data(
            layout_data=json.dumps(layout),button_items=json.dumps(buttons)))
        self.assertEqual(response.status_code,303,response.content)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['layout'],layout)
        self.assertEqual(json.loads(CardForm.for_card(self.card)['layout_data'].value()),layout)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        page=Client().get(f'/c/{self.card.public_id}')
        import re
        rendered=re.search(r'data-card-layout>\s*<script[^>]*>(.*?)</script>',page.content.decode(),re.S)
        self.assertIsNotNone(rendered)
        self.assertEqual(json.loads(rendered.group(1)),layout)
        self.assertNotContains(page,'size-handle')
        for key,value in [('width',0),('width',1.5),('height',0),('height',9),('column',-1),('row','2')]:
            invalid=deepcopy(layout);invalid['buttons']['0']['cells'][key]=value
            form=CardForm.for_card(self.card,self.data(layout_data=json.dumps(invalid),button_items=json.dumps(buttons)))
            self.assertFalse(form.is_valid(),(key,value))

    def test_mixed_tile_sizes_order_and_small_glyph_survive_save_and_publish(self):
        layout={'containers':{'contacts':{'mode':'tiles','columns':4,'gap':8}},
                'buttonOrder':[2,0,1],
                'buttons':{'0':{'span':1,'rowSpan':1,'shape':'icon','iconSize':12},
                           '1':{'span':2,'rowSpan':1,'shape':'auto'},
                           '2':{'span':2,'rowSpan':2,'shape':'auto'}}}
        buttons=[{'kind':'telegram','label':f'Контакт {i}','value':f'https://t.me/example_{i}',
                  'icon':{'source':'auto','size':12,'position':'left'}} for i in range(3)]
        page=self.client.post(f'/app/cards/{self.card.pk}/edit',self.data(
            layout_data=json.dumps(layout),button_items=json.dumps(buttons)))
        self.assertEqual(page.status_code,303,page.content)
        self.card.refresh_from_db();self.assertEqual(self.card.draft['layout'],layout)
        self.assertEqual(self.card.draft['buttons'][0]['icon']['position'],'left')
        form=CardForm.for_card(self.card);self.assertEqual(json.loads(form['layout_data'].value()),layout)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        self.assertContains(Client().get(f'/c/{self.card.public_id}'),'"rowSpan": 2')
        for value in (0,5,1.5,'2'):
            invalid=deepcopy(layout);invalid['buttons']['0']['rowSpan']=value
            form=CardForm.for_card(self.card,self.data(layout_data=json.dumps(invalid)))
            self.assertFalse(form.is_valid(),value)

    def test_customer_can_save_publish_and_reload_responsive_sizes_and_daisy(self):
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',self.data())
        self.assertEqual(response.status_code,303)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['layout'],sizes())
        self.assertEqual(self.card.draft['daisy']['items'][0]['value'],'https://t.me/anna')
        form=CardForm.for_card(self.card)
        self.assertEqual(json.loads(form['layout_data'].value()),sizes())
        publish_card(self.user,self.card.pk,self.card.draft_version)
        for designed in (False,True):
            if designed:
                content=deepcopy(self.card.draft);content['design']=fixtures.layout()
                save_card(self.user,self.card.pk,self.card.draft_version,content);self.card.refresh_from_db()
                publish_card(self.user,self.card.pk,self.card.draft_version)
            response=Client().get(f'/c/{self.card.public_id}')
            self.assertContains(response,'data-card-layout')
            self.assertContains(response,'class="daisy-center-icon"')
            self.assertContains(response,'class="daisy-center-label">Связаться</span>')
            self.assertContains(response,'href="https://t.me/anna"')
            self.assertContains(response,'aria-label="Почта"')
            self.assertNotContains(response,'size-handle')
        self.assertEqual(self.client.get(f'/app/cards/{self.card.pk}/design').status_code,200)

    def test_empty_daisy_hidden_and_legacy_save_preserves_layout(self):
        form=CardForm.for_card(self.card,self.data())
        self.assertTrue(form.is_valid(),form.errors)
        save_card(self.user,self.card.pk,self.card.draft_version,form.content);self.card.refresh_from_db()
        data=self.data();data.pop('layout_data');data['daisy_data']='{}'
        form=CardForm.for_card(self.card,data)
        self.assertTrue(form.is_valid(),form.errors)
        self.assertEqual(form.content['layout'],sizes());self.assertNotIn('daisy',form.content)
        save_card(self.user,self.card.pk,self.card.draft_version,form.content);self.card.refresh_from_db()
        publish_card(self.user,self.card.pk,self.card.draft_version)
        self.assertNotContains(Client().get(f'/c/{self.card.public_id}'),'data-daisy-toggle')

    def test_invalid_layout_and_daisy_are_not_saved(self):
        for extra in ({'layout_data':'[]'}, {'layout_data':'{"blocks":{"bio":{"width":999}}}'},
                      {'daisy_data':json.dumps({'label':'Контакты','items':[{'kind':'link','label':'Вредная','value':'javascript:alert(1)'}]})},
                      {'daisy_data':json.dumps({'label':'Контакты','items':[{'kind':'phone','label':'Звонок','value':'+79289091817'}]*9})}):
            form=CardForm.for_card(self.card,self.data(**extra))
            self.assertFalse(form.is_valid(),extra)
