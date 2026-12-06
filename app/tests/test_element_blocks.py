from copy import deepcopy
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, SimpleTestCase, Client
from django.template.loader import render_to_string
from cards.models import Asset, Card
from cards.services import save_card, publish_card
from cards.validation import validate_content
from cards.typography import render_text, remap_runs
from cards.templatetags.card_tags import gallery_playback
from cards.asset_cleanup import referenced_asset_ids
from tests import test_flexible_templates as fixtures
from tests.test_images import photo


class ElementBlockTests(TestCase):
    setUp = fixtures.FlexibleTemplateTests.setUp
    metadata = fixtures.FlexibleTemplateTests.metadata

    def prepare(self):
        content = deepcopy(self.card.draft)
        content['textBlocks'] = [{'id':'text-1234abcd','type':'elements','title':'Документы','text':'','items':[]}]
        content['layout'] = {'order':['identity','text-1234abcd','contacts'],'avatarAlign':'center'}
        save_card(self.admin,self.card.pk,self.card.draft_version,content)
        self.card.refresh_from_db()

    def upload(self, file, version=None):
        response = self.client.post(f'/app/cards/{self.card.pk}/content-media',
            {'operation':'element','block_id':'text-1234abcd','draft_version':version or self.card.draft_version,'file':file}, HTTP_ACCEPT='application/json')
        self.card.refresh_from_db()
        return response

    def test_multiple_documents_images_and_reordering_survive_template_copy_and_publication(self):
        self.prepare()
        for file in [SimpleUploadedFile('price.pdf',b'%PDF-1.4\nprice\n%%EOF'), photo(size=(1200,900)), SimpleUploadedFile('info.pdf',b'%PDF-1.4\ninfo\n%%EOF')]:
            response = self.upload(file)
            self.assertEqual(response.status_code,200,response.content)
        original = deepcopy(self.card.draft['textBlocks'][0]['items'])
        content = deepcopy(self.card.draft)
        content['textBlocks'][0]['items'].reverse()
        content['textBlocks'][0]['items'][1]['href'] = 'https://example.com/course'
        save_card(self.admin,self.card.pk,self.card.draft_version,content)
        fixtures.FlexibleTemplateTests.send(self)
        user, workspace = fixtures.FlexibleTemplateTests.customer(self)
        self.assertEqual(self.client.post('/app/templates',{'template_id':self.item.pk}).status_code,303)
        card = Card.objects.get(workspace=workspace)
        items = card.draft['textBlocks'][0]['items']
        self.assertEqual([i['id'] for i in items],[i['id'] for i in reversed(original)])
        self.assertTrue(all(i['assetId']!=o['assetId'] for i,o in zip(items,reversed(original))))
        self.assertEqual(Asset.objects.filter(workspace=workspace).count(),3)
        self.assertEqual(referenced_asset_ids(workspace.pk),{i['assetId'] for i in items})
        from django.utils import timezone
        user.email_verified_at=timezone.now();user.save(update_fields=['email_verified_at'])
        publish_card(user,card.pk,card.draft_version)
        response=Client().get(f'/c/{card.public_id}')
        self.assertContains(response,'Документы')
        self.assertContains(response,'data-photo-link')
        self.assertContains(response,'https://example.com/course')
        for item in items:
            asset = Client().get(f"/c/{card.public_id}/assets/{item['assetId']}?raw=1")
            self.assertEqual(asset.status_code,200)
            b''.join(asset.streaming_content)
        self.assertEqual(card.draft['layout']['avatarAlign'],'center')

    def test_grouped_contacts_keep_icons_geometry_and_links_through_template_and_publication(self):
        from cards.button_builder import clean_buttons
        self.prepare()
        content = deepcopy(self.card.draft)
        content.update(buttonLayout='tiles', buttons=clean_buttons([
            {'kind':'phone','label':'Мастер','value':'+79991234567','icon':{'source':'auto','size':30},'appearance':'plain'},
            {'kind':'telegram','label':'Telegram','value':'https://t.me/master_test'},
            {'kind':'email','label':'Почта','value':'test@example.com'},
        ]))
        content['layout']['buttons'] = {'0':{'shape':'circle','cells':{'width':1,'height':1}}, '1':{'cells':{'width':2,'height':1}}}
        content['textBlocks'][0]['items'] = [{'id':'item-12345678','kind':'button','label':'','buttonIndex':1}, {'id':'item-87654321','kind':'button','label':'','buttonIndex':0}]
        save_card(self.admin,self.card.pk,self.card.draft_version,content)
        fixtures.FlexibleTemplateTests.send(self)
        user, workspace = fixtures.FlexibleTemplateTests.customer(self)
        self.assertEqual(self.client.post('/app/templates',{'template_id':self.item.pk}).status_code,303)
        card = Card.objects.get(workspace=workspace)
        self.assertEqual(card.draft['textBlocks'],content['textBlocks'])
        self.assertEqual(card.draft['buttons'],content['buttons'])
        self.assertEqual(card.draft['layout']['buttons'],content['layout']['buttons'])
        from django.utils import timezone
        user.email_verified_at=timezone.now();user.save(update_fields=['email_verified_at'])
        publish_card(user,card.pk,card.draft_version)
        response=Client().get(f'/c/{card.public_id}')
        html=response.content.decode()
        for index in range(3): self.assertContains(response,f'data-layout-button="{index}"',count=1)
        self.assertIn('href="tel:+79991234567"',html)
        self.assertIn('href="https://t.me/master_test"',html)
        self.assertLess(html.index('data-element-id="item-12345678"'),html.index('data-element-id="item-87654321"'))
        self.assertContains(response,'element-button-grid',count=1)

    def test_removing_document_block_keeps_pdf_contacts_and_other_element_groups(self):
        import json
        from cards.forms import CardForm
        from cards.client_content import block_has_content
        self.prepare()
        self.assertEqual(self.upload(SimpleUploadedFile('declaration.pdf',b'%PDF-1.4\n%%EOF')).status_code,200)
        asset_id=self.card.draft['textBlocks'][0]['items'][0]['assetId']
        content=deepcopy(self.card.draft)
        content.update(buttonLayout='tiles',document={'assetId':asset_id,'label':'Декларации'},buttons=[{'kind':'file','label':'Декларация 1','value':''},{'kind':'file','label':'Декларация 2','value':''}])
        content['textBlocks'].append({'id':'text-87654321','type':'elements','title':'Другая декларация','text':'','items':[{'id':'item-87654321','kind':'pdf','assetId':asset_id,'label':'PDF'}]})
        save_card(self.admin,self.card.pk,self.card.draft_version,content)
        self.card.refresh_from_db()
        form=CardForm.for_card(self.card);payload={name:form[name].value() or '' for name in form.fields}
        payload.update(builder_mode='tiles',removed_blocks='["document"]',text_blocks_data=json.dumps(content['textBlocks'][1:]))
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',payload)
        self.assertEqual(response.status_code,303,response.content);self.card.refresh_from_db()
        self.assertEqual(self.card.draft['document']['assetId'],asset_id)
        self.assertEqual(self.card.draft['buttons'],content['buttons'])
        self.assertEqual(self.card.draft['textBlocks'],content['textBlocks'][1:])
        self.assertFalse(block_has_content(self.card.draft,'document'))
        page=self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertContains(page,'data-layout-button="0"');self.assertContains(page,'data-layout-button="1"')
        self.assertIn(asset_id,referenced_asset_ids(self.card.workspace_id))
        version=self.card.draft_version
        response=self.client.post(f'/app/cards/{self.card.pk}/content-media',{'operation':'remove_pdf','draft_version':version})
        self.assertEqual(response.status_code,302);self.card.refresh_from_db()
        self.assertEqual(self.card.draft['document']['assetId'],asset_id)

    def test_grouped_gallery_photo_survives_template_copy_and_is_not_duplicated_in_carousel(self):
        self.prepare()
        from cards.visual_views import upload_gallery
        upload_gallery(self.admin,self.card.pk,self.card.draft_version,photo())
        self.card.refresh_from_db()
        content=deepcopy(self.card.draft);photo_id=content['galleryAssetIds'][0]
        content['mediaLinks']={photo_id:'https://example.com/course'}
        content['textBlocks'][0]['items']=[{'id':'item-12345678','kind':'photo','label':'Курс','photoId':photo_id}]
        save_card(self.admin,self.card.pk,self.card.draft_version,content)
        fixtures.FlexibleTemplateTests.send(self)
        user,workspace=fixtures.FlexibleTemplateTests.customer(self)
        response=self.client.post('/app/templates',{'template_id':self.item.pk})
        self.assertEqual(response.status_code,303,response.content)
        card=Card.objects.get(workspace=workspace)
        shared=card.draft['textBlocks'][0]['items'][0]['photoId']
        self.assertNotEqual(shared,photo_id)
        self.assertIn(shared,card.draft['design']['carousel']['photos'])
        validate_content(card.draft,workspace=workspace)
        from django.utils import timezone
        user.email_verified_at=timezone.now();user.save(update_fields=['email_verified_at'])
        publish_card(user,card.pk,card.draft_version)
        page=Client().get(f'/c/{card.public_id}')
        self.assertContains(page,'data-element-id="item-12345678"',count=1)
        self.assertNotContains(page,f'data-slide-id="{shared}"')
        self.assertContains(page,'https://example.com/course')
        invalid=deepcopy(card.draft);invalid['textBlocks'][0]['items'][0]['photoId']=photo_id
        with self.assertRaises(ValidationError):validate_content(invalid,workspace=workspace)

    def test_grouped_contacts_reject_missing_duplicate_and_forged_references(self):
        self.prepare()
        content=deepcopy(self.card.draft)
        content.update(buttonLayout='tiles',buttons=[{'kind':'phone','label':'Мастер','value':'+79991234567'}])
        item={'id':'item-12345678','kind':'button','label':'','buttonIndex':0}
        content['textBlocks'][0]['items']=[item]
        validate_content(content,workspace=self.card.workspace)
        for patch in [{'buttonIndex':1},{'buttonIndex':True},{'assetId':'00000000-0000-0000-0000-000000000000'},{'url':'https://example.com'}]:
            invalid=deepcopy(content);invalid['textBlocks'][0]['items'][0].update(patch)
            with self.assertRaises(ValidationError):validate_content(invalid,workspace=self.card.workspace)
        invalid=deepcopy(content);invalid['textBlocks'].append({'id':'text-87654321','type':'elements','title':'Другой','text':'','items':[{**item,'id':'item-87654321'}]})
        with self.assertRaises(ValidationError):validate_content(invalid,workspace=self.card.workspace)

    def test_upload_rejects_stale_version_invalid_pdf_and_nonexistent_block_without_leaking_assets(self):
        self.prepare();version=self.card.draft_version
        self.assertEqual(self.upload(SimpleUploadedFile('bad.pdf',b'%PDF-1.4 broken')).status_code,400)
        self.assertFalse(Asset.objects.exists())
        self.assertEqual(self.upload(photo()).status_code,200)
        self.assertEqual(self.upload(photo(),version=version).status_code,409)
        self.assertEqual(Asset.objects.count(),1)

    def test_foreign_file_and_pdf_disguised_as_image_are_rejected(self):
        self.prepare();self.upload(SimpleUploadedFile('file.pdf',b'%PDF-1.4\n%%EOF'))
        content=deepcopy(self.card.draft)
        validate_content(content,workspace=self.card.workspace)
        content['textBlocks'][0]['items'][0]['kind']='image'
        with self.assertRaises(ValidationError):validate_content(content,workspace=self.card.workspace)
        _, workspace=fixtures.FlexibleTemplateTests.customer(self)
        content['textBlocks'][0]['items'][0]['kind']='pdf'
        with self.assertRaises(ValidationError):validate_content(content,workspace=workspace)

    def test_gallery_photo_link_and_playback_are_in_published_html(self):
        self.prepare()
        from cards.visual_views import upload_gallery
        asset=upload_gallery(self.admin,self.card.pk,self.card.draft_version,photo())
        self.card.refresh_from_db();content=deepcopy(self.card.draft)
        content.update(mediaLinks={str(asset.pk):'https://example.com/training'},gallerySettings={'photos':{'autoplay':True,'interval':3},'videos':{'autoplay':True,'interval':7}})
        save_card(self.admin,self.card.pk,self.card.draft_version,content)
        html=render_to_string('cards/carousel.html',{'content':content,'card':self.card,'preview':True})
        self.assertIn('href="https://example.com/training"',html)
        self.assertIn('data-autoplay="true"',html);self.assertIn('data-interval="3"',html)
        self.assertEqual(gallery_playback(content,'videos')['interval'],7)
        fixtures.FlexibleTemplateTests.send(self)
        user, workspace=fixtures.FlexibleTemplateTests.customer(self)
        self.client.post('/app/templates',{'template_id':self.item.pk})
        copied=Card.objects.get(workspace=workspace)
        shared=copied.draft['design']['carousel']['photos'][0]
        self.assertEqual(copied.draft['mediaLinks'][shared],'https://example.com/training')


class InlineLinkTests(SimpleTestCase):
    def content(self):
        from cards.models import empty_content
        content=empty_content()
        content['bio']='Нажмите тут 😀'
        content['typography']={'fields':{'bio':{'runs':[{'start':8,'end':11,'href':'https://example.com/?a=1&b=2','fontWeight':'bold'}]}}}
        return content

    def test_links_are_escaped_and_survive_text_range_remapping(self):
        content=self.content();validate_content(content)
        html=str(render_text(content,'bio',content['bio']))
        self.assertIn('>тут</a>',html);self.assertIn('target="_blank"',html);self.assertIn('&amp;b=2',html)
        before=content['bio'];after='😀 '+before
        runs=remap_runs(content['typography']['fields']['bio']['runs'],before,after)
        self.assertEqual(runs[0]['start'],10);self.assertEqual(runs[0]['href'],'https://example.com/?a=1&b=2')

    def test_unsafe_inline_image_and_element_links_never_validate(self):
        for value in ['javascript:alert(1)','data:text/html,test','https://user:pass@example.com/','https://example.com/\nfoo']:
            content=self.content();content['typography']['fields']['bio']['runs'][0]['href']=value
            with self.subTest(value=value),self.assertRaises(ValidationError):validate_content(content)

    def test_playback_defaults_preserve_saved_intervals_and_reject_invalid_new_values(self):
        self.assertEqual(gallery_playback({},'photos'),{'autoplay':False,'interval':3})
        self.assertEqual(gallery_playback({'design':{'carousel':{'interval':11,'autoplay':True}}},'photos')['interval'],11)
        content=self.content()
        for interval in [0,1,121,3.5,True]:
            content['gallerySettings']={'photos':{'interval':interval}}
            with self.subTest(interval=interval),self.assertRaises(ValidationError):validate_content(content)
