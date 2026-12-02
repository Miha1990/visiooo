import json
from copy import deepcopy
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from django.test import SimpleTestCase, TestCase, override_settings, Client
from django.utils import timezone
from cards.forms import CardForm
from cards.models import Card
from cards.services import publish_card
from cards.validation import validate_content
from tests import test_flexible_templates as fixtures

BLOCKS=[{'id':'text-a1234567','text':'Первая строка\nВторая строка'},
        {'id':'text-b1234567','text':'<script>alert(1)</script>'}]


class TextBlockSchemaTests(SimpleTestCase):
    def content(self):
        return {'schemaVersion':1,'name':'Анна','template':'classic','accent':'#2457db','links':[],
                'textBlocks':deepcopy(BLOCKS),'layout':{'order':['text-b1234567','text-a1234567'],
                'blocks':{'text-a1234567':{'widthMode':'fill','offsetY':8}}},
                'typography':{'fields':{'text-a1234567':{'font':'lora','fontSize':24,
                'runs':[{'start':0,'end':6,'fontWeight':'bold','fontStyle':'italic','color':'#123456'}]}}}}

    def test_text_rendering_is_plain_and_empty_public_blocks_are_omitted(self):
        content=self.content();validate_content(content)
        html=render_to_string('cards/text_blocks.html',{'content':content})
        self.assertIn('Первая</span> строка\nВторая строка',html)
        self.assertIn('&lt;script&gt;',html);self.assertNotIn('<script>',html)
        self.assertIn('--text-size:24px',html);self.assertIn('--run-weight:bold;--run-style:italic',html)
        content['textBlocks']=[{'id':'text-a1234567','text':' \n '}]
        self.assertNotIn('data-text-block=',render_to_string('cards/text_blocks.html',{'content':content}))
        self.assertIn('data-text-block=',render_to_string('cards/text_blocks.html',{'content':content,'preview':True}))

    def test_ids_counts_lengths_and_rich_text_ranges_are_validated(self):
        for blocks in ([{'id':'text-a1234567','text':'a'},{'id':'text-a1234567','text':'b'}],
                       [{'id':'text-a1234567','text':'a'*1001}], [{'id':'<script>','text':'a'}],
                       [{'id':'text-a1234567','text':'a\x00'}],
                       [{'id':f'text-{i:08x}','text':'a'} for i in range(21)]):
            content=self.content();content.pop('typography');content['textBlocks']=blocks
            with self.subTest(blocks=blocks[:1]),self.assertRaises(ValidationError):validate_content(content)

    def test_disclosure_title_body_and_native_closed_rendering(self):
        content=self.content()
        content['textBlocks'][0].update(type='disclosure',title='Что можно заказать? <img src=x>')
        validate_content(content)
        html=render_to_string('cards/text_blocks.html',{'content':content})
        self.assertIn('<details class="card-disclosure" data-card-disclosure>',html)
        self.assertIn('Что можно заказать? &lt;img src=x&gt;',html)
        self.assertIn('card-disclosure-chevron',html)
        self.assertNotIn('<img src=x>',html)
        self.assertNotIn(' open',html)
        for patch in ({'title':''},{'title':' '*3},{'title':'a'*121},{'title':'two\nlines'},
                      {'type':'unknown'},{'title':None}):
            invalid=deepcopy(content);invalid['textBlocks'][0].update(patch)
            with self.subTest(patch=patch),self.assertRaises(ValidationError):validate_content(invalid)
        for missing in ('type','title'):
            invalid=deepcopy(content);invalid['textBlocks'][0].pop(missing)
            with self.subTest(missing=missing),self.assertRaises(ValidationError):validate_content(invalid)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class TextBlockFlowTests(TestCase):
    setUp=fixtures.FlexibleTemplateTests.setUp
    metadata=fixtures.FlexibleTemplateTests.metadata
    send=fixtures.FlexibleTemplateTests.send
    customer=fixtures.FlexibleTemplateTests.customer

    def test_disclosure_survives_editor_template_and_public_card(self):
        blocks=[{'id':'text-a1234567','type':'disclosure','title':'Что можно заказать?',
                 'text':'Одежду, обувь и аксессуары.\nУсловия согласуем заранее.'}]
        form=CardForm.for_card(self.card);data={name:form[name].value() or '' for name in form.fields}
        data.update(text_blocks_data=json.dumps(blocks),layout_data=json.dumps({'order':['identity','text-a1234567']}))
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',data)
        self.assertEqual(response.status_code,303,response.content)
        self.card.refresh_from_db();self.assertEqual(self.card.draft['textBlocks'],blocks)
        self.assertContains(self.client.get(f'/app/cards/{self.card.pk}/edit'),'data-card-disclosure')
        self.send();user,workspace=self.customer();self.client.post('/app/templates',{'template_id':self.item.pk})
        user.email_verified_at=timezone.now();user.save(update_fields=['email_verified_at'])
        card=Card.objects.get(workspace=workspace)
        self.assertEqual(card.draft['textBlocks'],blocks)
        for designed in (True,False):
            if not designed:
                card.draft.pop('design',None);card.save()
            publish_card(user,card.pk,card.draft_version)
            page=Client().get(f'/c/{card.public_id}')
            self.assertContains(page,'<details class="card-disclosure" data-card-disclosure>')
            self.assertContains(page,'Что можно заказать?')
            self.assertContains(page,'Одежду, обувь и аксессуары.')

    def test_admin_text_blocks_save_publish_copy_and_render_in_both_card_layouts(self):
        form=CardForm.for_card(self.card);data={name:form[name].value() or '' for name in form.fields}
        typography={'fields':{'text-a1234567':{'fontSize':24,'align':'center','fontWeight':'bold'}}}
        order=['identity','text-b1234567','text-a1234567','contacts']
        data.update(text_blocks_data=json.dumps(BLOCKS),typography_data=json.dumps(typography),layout_data=json.dumps({'order':order}))
        page=self.client.post(f'/app/cards/{self.card.pk}/edit',data);self.assertEqual(page.status_code,303,page.content)
        self.card.refresh_from_db();self.assertEqual(self.card.draft['textBlocks'],BLOCKS)
        self.assertContains(self.client.get(f'/app/cards/{self.card.pk}/edit'),'card-text-blocks.js')
        self.send();user,workspace=self.customer();self.client.post('/app/templates',{'template_id':self.item.pk})
        user.email_verified_at=timezone.now();user.save(update_fields=['email_verified_at'])
        card=Card.objects.get(workspace=workspace)
        self.assertEqual(card.draft['textBlocks'],BLOCKS);self.assertEqual(card.draft['typography'],typography)
        for designed in (True,False):
            if not designed:
                card.draft.pop('design',None);card.draft['template']='classic';card.save()
            publish_card(user,card.pk,card.draft_version)
            page=Client().get(f'/c/{card.public_id}')
            self.assertContains(page,'data-text-block="text-a1234567"');self.assertContains(page,'--text-size:24px')
            self.assertContains(page,'&lt;script&gt;');self.assertNotContains(page,'<script>alert(1)</script>')
        # Older integrations preserve text blocks when the new field is omitted.
        card.refresh_from_db();form=CardForm.for_card(card);data={name:form[name].value() or '' for name in form.fields};data.pop('text_blocks_data')
        self.assertEqual(self.client.post(f'/app/cards/{card.pk}/edit',data).status_code,303)
        card.refresh_from_db();self.assertEqual(card.draft['textBlocks'],BLOCKS)
        data['draft_version']=card.draft_version;data['text_blocks_data']='[]';data['typography_data']='{}'
        self.assertEqual(self.client.post(f'/app/cards/{card.pk}/edit',data).status_code,303)
        card.refresh_from_db();self.assertEqual(card.draft['textBlocks'],[])
