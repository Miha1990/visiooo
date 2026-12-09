import json
from copy import deepcopy
from django.test import TestCase, Client
from cards.forms import CardForm
from cards.designs import DEFAULT
from cards.services import publish_card, save_card
from cards.button_builder import clean_buttons, initial_buttons
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from tests import test_visual_editor as fixtures
from tests.test_images import photo


class ButtonBuilderTests(TestCase):
    setUp = fixtures.VisualEditorTests.setUp

    def test_empty_titles_for_every_button_kind_save_publish_and_remain_empty(self):
        import re
        from cards.button_builder import TYPES, SOCIAL_INPUTS
        buttons = []
        for kind in TYPES:
            target = '+79289091817' if kind in ('phone','other_phone','whatsapp') else 'person@example.test' if kind == 'email' else 'https://example.com/file.pdf' if kind == 'file' else 'https://example.com/page'
            rules = SOCIAL_INPUTS.get(kind, {})
            if rules.get('prefix'): target = rules['prefix'] + 'person'
            elif rules.get('hosts'): target = 'https://' + rules['hosts'][0] + '/person'
            buttons.append({'kind':kind, 'label':'   ', 'value':target})
        data = self.payload(buttons)
        data['daisy_data'] = json.dumps({'label':'', 'items':buttons[:3]})
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit', data).status_code, 303)
        self.card.refresh_from_db()
        self.assertTrue(all(item['label'] == '' for item in self.card.draft['buttons']))
        self.assertEqual(self.card.draft['daisy']['label'], '')
        initial = json.loads(CardForm.for_card(self.card)['button_items'].value())
        self.assertTrue(all(item['label'] == '' for item in initial))
        publish_card(self.user,self.card.pk,self.card.draft_version)
        html = Client().get(f'/c/{self.card.public_id}').content.decode()
        anchors = re.findall(r'<a class="builder-contact-button".*?</a>', html, re.S)
        self.assertEqual(len(anchors), len(buttons))
        for anchor in anchors:
            self.assertIn('<img ', anchor)
            self.assertIn('aria-label="', anchor)
            self.assertNotIn('<span', anchor)

    def payload(self, buttons):
        form = CardForm.for_card(self.card)
        data = {name:form[name].value() or '' for name in form.fields}
        data.update(builder_mode='tiles', button_items=json.dumps(buttons))
        return data

    def test_multiline_button_label_survives_editor_save_and_publication(self):
        buttons=[{'kind':'phone','label':'Позвонить\nменеджеру','value':'+79991234567',
                  'icon':{'source':'auto','position':'right'}}]
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',self.payload(buttons))
        self.assertEqual(response.status_code,303)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['buttons'],buttons)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        public=Client().get(f'/c/{self.card.public_id}')
        self.assertContains(public,'Позвонить\nменеджеру')
        self.assertContains(public,'data-icon-position="right"')
        for label in ('Текст\tтабуляция','Текст\x00','Текст\x1b'):
            with self.assertRaises(ValidationError):
                clean_buttons([{**buttons[0],'label':label}])

    def test_removed_media_stays_published_until_next_publication(self):
        upload=fixtures.VisualEditorTests.upload
        self.assertEqual(upload(self,'gallery',photo()).status_code,200)
        self.assertEqual(upload(self,'pdf',SimpleUploadedFile('price.pdf',b'%PDF-1.4\n%%EOF')).status_code,200)
        self.card.refresh_from_db()
        publish_card(self.user,self.card.pk,self.card.draft_version)
        self.card.refresh_from_db()
        old=deepcopy(self.card.published_revision.content)
        data=self.payload([])
        data['removed_blocks']=json.dumps(['carousel','document'])
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',data)
        self.assertEqual(response.status_code,303)
        self.card.refresh_from_db()
        self.assertNotIn('galleryAssetIds',self.card.draft)
        self.assertNotIn('document',self.card.draft)
        self.assertEqual(self.card.published_revision.content,old)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        self.card.refresh_from_db()
        self.assertNotIn('galleryAssetIds',self.card.published_revision.content)
        self.assertNotIn('document',self.card.published_revision.content)

    def test_invalid_removed_blocks_cannot_delete_other_card_data(self):
        for removed in ('["name"]','{}','null','[[]]','broken'):
            with self.subTest(removed=removed):
                data=self.payload([])
                data['removed_blocks']=removed
                form=CardForm.for_card(self.card,data)
                self.assertFalse(form.is_valid())

    def test_builder_saves_order_titles_and_destinations_then_publishes_without_duplicates(self):
        buttons=[{'kind':'phone','label':'Позвонить','value':'89289091817'},
                 {'kind':'vk','label':'Мой VK','value':'vk.com/person'},
                 {'kind':'other_phone','label':'Офис','value':'+74951234567'},
                 {'kind':'link','label':'Наш сайт','value':'google.com'}]
        response=self.client.post(f'/app/cards/{self.card.pk}/edit', self.payload(buttons))
        self.assertEqual(response.status_code,303)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['buttons'][0]['value'],'+79289091817')
        self.assertEqual(self.card.draft['buttons'][1]['label'],'Мой VK')
        publish_card(self.user,self.card.pk,self.card.draft_version)
        response=Client().get(f'/c/{self.card.public_id}')
        self.assertContains(response,'data-button-layout="tiles"')
        self.assertContains(response,'class="builder-contact-button"',count=4)
        self.assertContains(response,'href="https://vk.com/person"',count=1)
        self.assertContains(response,'href="tel:+74951234567"')
        self.assertIn('TEL;TYPE=VOICE:+74951234567',Client().get(f'/c/{self.card.public_id}/contact.vcf').content.decode())

    def test_existing_content_is_available_in_new_builder_without_modifying_snapshot(self):
        content={**self.card.draft,'phone':'+79289091817','email':'a@example.test','links':[{'label':'Сайт','url':'https://example.com'}],
                 'socials':{'telegram':'https://t.me/example'}}
        old=deepcopy(content); buttons=initial_buttons(content)
        self.assertEqual(len(buttons),4);self.assertEqual(content,old)
        save_card(self.user,self.card.pk,self.card.draft_version,content);self.card.refresh_from_db()
        response=self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertContains(response,'card-builder.js');self.assertContains(response,'builder-options')
        self.card.refresh_from_db();self.assertNotIn('buttonLayout',self.card.draft)

    def test_icon_size_saves_and_publishes_without_losing_caption_or_link(self):
        data=self.payload([{'kind':'telegram','label':'Напишите мне','value':'t.me/person'}])
        data['layout_data']=json.dumps({'buttons':{'0':{'shape':'icon','height':16,'iconSize':16}}})
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit',data).status_code,303)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['layout']['buttons']['0'],{'shape':'icon','height':16,'iconSize':16})
        self.assertEqual(self.card.draft['buttons'][0]['label'],'Напишите мне')
        publish_card(self.user,self.card.pk,self.card.draft_version)
        self.card.refresh_from_db()
        self.assertEqual(self.card.published_revision.content['layout']['buttons']['0']['shape'],'icon')
        self.assertEqual(self.card.published_revision.content['layout']['buttons']['0']['iconSize'],16)
        response=Client().get(f'/c/{self.card.public_id}')
        self.assertContains(response,'href="https://t.me/person"')
        self.assertContains(response,'aria-label="Напишите мне"')

    def test_plain_appearance_survives_editing_and_publication_for_buttons_and_daisy(self):
        button={'kind':'telegram','label':'Написать','value':'t.me/person','appearance':'plain'}
        data=self.payload([button])
        data['daisy_data']=json.dumps({'label':'Контакты','items':[button]})
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit',data).status_code,303)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['buttons'][0]['appearance'],'plain')
        self.assertEqual(json.loads(CardForm.for_card(self.card)['button_items'].value())[0]['appearance'],'plain')
        publish_card(self.user,self.card.pk,self.card.draft_version)
        response=Client().get(f'/c/{self.card.public_id}')
        self.assertContains(response,'data-button-appearance="plain"',count=2)
        button['appearance']='framed'
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit',self.payload([button])).status_code,303)
        self.card.refresh_from_db()
        self.assertNotIn('appearance',self.card.draft['buttons'][0])

    def test_empty_legacy_phone_and_email_titles_do_not_return_on_reopen(self):
        from django.template.loader import render_to_string
        form=CardForm.for_card(self.card)
        data={name:form[name].value() or '' for name in form.fields}
        data.update(phone='+79289091817',phone_label='',email='person@example.test',email_label='')
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit',data).status_code,303)
        self.card.refresh_from_db()
        reopened=CardForm.for_card(self.card)
        for kind in ('phone','email'):
            self.assertEqual(reopened[kind+'_label'].value(),'')
            self.assertEqual(initial_buttons(self.card.draft)[0 if kind=='phone' else 1]['label'],'')
        for designed in (False,True):
            content={**self.card.draft}
            if designed: content['design']=deepcopy(DEFAULT)
            html=render_to_string('cards/fragment.html',{'content':content,'card':self.card,'preview':True})
            self.assertNotIn('class="contact-detail"',html)
            self.assertIn('aria-label="Телефон"',html)

    def test_background_control_is_available_and_empty_cards_have_no_layer(self):
        response=self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertContains(response,'data-image-slot="background"')
        self.assertEqual({panel['target'] for panel in response.context['image_panels']},{'logo','background','header','avatar'})
        design=deepcopy(DEFAULT)
        save_card(self.user,self.card.pk,1,{**self.card.draft,'design':design})
        response=self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertNotContains(response,'class="card-background-stage"')
        self.card.refresh_from_db();publish_card(self.user,self.card.pk,self.card.draft_version)
        self.assertNotContains(Client().get(f'/c/{self.card.public_id}'),'class="card-background-stage"')

    def test_save_and_close_saves_draft_and_returns_to_selected_card(self):
        data=self.payload([{'kind':'telegram','label':'Telegram','value':'t.me/person'}])
        data.update(name='Новое имя',save_and_close='yes')
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',data)
        self.assertEqual(response.status_code,303)
        self.assertEqual(response['Location'],f'/app/cards?card={self.card.pk}')
        self.card.refresh_from_db();self.assertEqual(self.card.draft['name'],'Новое имя')
        self.assertEqual(self.card.draft['buttons'][0]['value'],'https://t.me/person')
        self.assertEqual(self.card.status,'draft')
        data.update(name='',draft_version=self.card.draft_version)
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit',data).status_code,422)

    def test_phone_extension_and_social_usernames_save_and_publish(self):
        data=self.payload([{'kind':'phone','label':'Офис','value':'+7 (928) 909-18-17','extension':'123'},
                           {'kind':'whatsapp','label':'WhatsApp','value':'89289091817'},
                           {'kind':'telegram','label':'Telegram','value':'@person'}])
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit',data).status_code,303)
        self.card.refresh_from_db();publish_card(self.user,self.card.pk,self.card.draft_version)
        response=Client().get(f'/c/{self.card.public_id}')
        for url in ['tel:+79289091817;ext=123','https://wa.me/79289091817','https://t.me/person']:
            self.assertContains(response,f'href="{url}"')

    def test_logo_is_independent_and_uses_owned_asset_routes(self):
        response=self.client.post('/app/assets',{'card_id':str(self.card.pk),'draft_version':1,'target':'logo','image':photo()})
        self.assertEqual(response.status_code,303)
        self.card.refresh_from_db();asset=self.card.draft['logoAssetId']
        self.assertNotIn('avatarAssetId',self.card.draft);self.assertNotIn('backgroundAssetId',self.card.draft)
        image_response=self.client.get(f'/app/cards/{self.card.pk}/assets/{asset}')
        self.assertEqual(image_response.status_code,200);b''.join(image_response.streaming_content)
        publish_card(self.user,self.card.pk,self.card.draft_version)
        self.assertContains(Client().get(f'/c/{self.card.public_id}'),'class="card-logo"')

    def test_public_photo_has_no_qr_toggle_but_owner_keeps_it(self):
        self.client.post('/app/assets',{'card_id':str(self.card.pk),'draft_version':1,'target':'avatar','image':photo()})
        self.card.refresh_from_db()
        for designed in (False,True):
            if designed:
                save_card(self.user,self.card.pk,self.card.draft_version,{**self.card.draft,'design':deepcopy(DEFAULT)})
                self.card.refresh_from_db()
            publish_card(self.user,self.card.pk,self.card.draft_version)
            public=Client().get(f'/c/{self.card.public_id}')
            self.assertContains(public,'avatar-photo-face')
            self.assertNotContains(public,'data-avatar-toggle')
            self.assertNotContains(public,'data-avatar-qr')
            self.assertNotContains(public,'Нажмите на фото, чтобы показать QR')
            self.assertContains(self.client.get(f'/app/cards/{self.card.pk}/edit'),'data-avatar-toggle')

    def test_invalid_buttons_are_rejected_and_local_file_can_wait_for_upload(self):
        for item in [{'kind':'bad','label':'X','value':'https://example.com'},
                     {'kind':'link','label':'X','value':'javascript:alert(1)'},
                     {'kind':'phone','label':'X','value':'bad'}]:
            with self.assertRaises(ValidationError):clean_buttons([item])
        self.assertEqual(clean_buttons([{'kind':'file','label':'Прайс','value':''}])[0]['value'],'')
        with self.assertRaises(ValidationError):clean_buttons([{'kind':'link','label':'X','value':'example.com'}]*31)

    def test_catalogue_design_uses_same_button_grid_and_omits_incomplete_file(self):
        data=self.payload([{'kind':'link','label':'Сайт','value':'example.com'}, {'kind':'youtube','label':'Мой канал','value':'youtube.com/@demo'}])
        save_card(self.user,self.card.pk,self.card.draft_version,{**self.card.draft,'design':deepcopy(DEFAULT)})
        self.card.refresh_from_db();data.update(template='design',draft_version=self.card.draft_version)
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit',data).status_code,303)
        self.card.refresh_from_db();publish_card(self.user,self.card.pk,self.card.draft_version)
        self.assertContains(Client().get(f'/c/{self.card.public_id}'),'class="builder-contact-button"',count=2)
        data=self.payload([{'kind':'file','label':'Прайс','value':''}])
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit',data).status_code,303)
        self.card.refresh_from_db();publish_card(self.user,self.card.pk,self.card.draft_version)
        self.assertNotContains(Client().get(f'/c/{self.card.public_id}'),'builder-contact-buttons')

    def test_uploaded_pdf_becomes_one_download_button(self):
        data=self.payload([{'kind':'file','label':'Мой прайс','value':''}])
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/edit',data).status_code,303)
        self.card.refresh_from_db()
        response=self.client.post(f'/app/cards/{self.card.pk}/content-media',{
            'operation':'pdf','draft_version':self.card.draft_version,
            'file':SimpleUploadedFile('price.pdf',b'%PDF-1.4\n1 0 obj <<>> endobj\n%%EOF',content_type='application/pdf')})
        self.assertEqual(response.status_code,302)
        self.card.refresh_from_db();publish_card(self.user,self.card.pk,self.card.draft_version)
        response=Client().get(f'/c/{self.card.public_id}')
        self.assertContains(response,'class="builder-contact-button"',count=1)
        self.assertNotContains(response,'class="card-pdf-button"')
        self.assertContains(response,self.card.draft['document']['assetId'])
