import json
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from billing.models import Subscription
from cards.designs import DEFAULT
from cards.forms import CardForm
from cards.models import Card, CardTemplate, ButtonIconAsset, LibraryIcon, Asset
from cards.services import create_card, publish_card, save_card
from cards.template_cards import start_editor, send_to_catalog
from tests.test_images import photo
from workspaces.models import Workspace, Membership

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="currentColor" d="M0 0h24v24H0z"/></svg>'


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class FlexibleTemplateTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(PRIVATE_MEDIA_ROOT=Path(folder.name))
        settings.enable()
        self.addCleanup(settings.disable)
        self.admin = User.objects.create_superuser('flex-admin@example.test', 'password')
        self.item = CardTemplate.objects.create(name='Адвокат', draft=deepcopy(DEFAULT))
        self.card = start_editor(self.admin, self.item)
        self.client.force_login(self.admin)

    def metadata(self, **kwargs):
        self.card.refresh_from_db()
        return {'name': 'Адвокат', 'description': 'Шаблон адвоката', 'category': 'Юристы',
                'draft_version': self.card.draft_version, 'shared_media': 'yes', **kwargs}

    def send(self):
        response = self.client.post(f'/control/template-cards/{self.card.pk}/publish', self.metadata())
        self.assertEqual(response.status_code, 303, response.content)
        self.item.refresh_from_db()

    def customer(self):
        user = User.objects.create_user('flex-customer@example.test', 'password')
        workspace = Workspace.objects.create(owner=user)
        Membership.objects.create(user=user, workspace=workspace)
        Subscription.objects.create(workspace=workspace, status='active', paid_until=timezone.now()+timedelta(days=10))
        self.client.force_login(user)
        return user, workspace

    def save_buttons(self, buttons, layout=None):
        self.card.refresh_from_db()
        form = CardForm.for_card(self.card)
        payload = {name: form[name].value() or '' for name in form.fields}
        payload.update(name='Образец адвоката', builder_mode='tiles', button_items=json.dumps(buttons),
                       layout_data=json.dumps(layout or {}))
        response = self.client.post(f'/app/cards/{self.card.pk}/edit', payload, headers={'Accept':'application/json'})
        self.assertEqual(response.status_code, 200, response.content)
        self.card.refresh_from_db()

    def test_same_editor_icons_layout_and_no_subscription_or_publication_controls(self):
        page = self.client.get(f'/app/cards/{self.card.pk}/edit')
        for text in ['card-builder.js', 'card-inline.js', 'icon-settings.js', 'data-template-mode="true"', 'Отправить в шаблоны']:
            self.assertContains(page, text)
        self.assertNotContains(page, 'Опубликовать визитку')
        self.assertNotContains(page, 'Для публикации нужен активный Профи')
        self.assertNotContains(page, 'id="public-url"')
        self.assertEqual(start_editor(self.admin, self.item).pk, self.card.pk)
        personal = create_card(self.admin)
        home = self.client.get('/app/cards')
        self.assertEqual(list(home.context['cards']), [personal])
        self.assertNotIn(self.card, list(self.client.get('/app/analytics').context['cards']))
        self.assertEqual(self.client.get(f'/c/{self.card.public_id}').status_code, 404)
        with self.assertRaises(ValidationError):
            publish_card(self.admin, self.card.pk, self.card.draft_version)

    def test_library_icons_blank_slots_and_geometry_survive_template_selection(self):
        LibraryIcon.objects.create(name='lucide:scale', svg=SVG.decode(), monochrome=True)
        button = {'kind':'phone', 'label':'', 'value':'', 'appearance':'plain',
                  'icon':{'source':'library','name':'lucide:scale','colorMode':'theme','size':36,'position':'only'}}
        layout = {'buttons':{'0':{'shape':'icon','iconSize':36,'height':36}}, 'buttonOrder':[0]}
        self.save_buttons([button], layout)
        self.send()
        user, workspace = self.customer()
        self.client.post('/app/templates', {'template_id':self.item.pk})
        card = Card.objects.get(workspace=workspace)
        self.assertEqual(card.draft['buttons'], [button])
        self.assertEqual(card.draft['layout'], layout)
        self.assertNotIn('phone', card.draft)
        self.assertEqual(card.draft['name'], 'Образец адвоката')
        self.assertContains(self.client.get(f'/app/cards/{card.pk}/edit'), 'lucide:scale')
        with self.assertRaises(ValidationError):
            publish_card(user, card.pk, card.draft_version)
        snapshot = deepcopy(card.draft)
        self.card.draft['buttons'][0]['label'] = 'Другой'
        self.card.save()
        card.refresh_from_db()
        self.assertEqual(card.draft, snapshot)

    def test_custom_upload_is_copied_and_preview_exposes_only_published_icons(self):
        response = self.client.post(f'/app/cards/{self.card.pk}/icons/upload', {'file':SimpleUploadedFile('scale.svg',SVG)})
        self.assertEqual(response.status_code, 201)
        original = ButtonIconAsset.objects.get(pk=response.json()['id'])
        self.save_buttons([{'kind':'telegram','label':'Написать','value':'https://t.me/demo_lawyer',
                            'icon':{'source':'custom','customAssetId':str(original.pk),'colorMode':'theme'}}])
        self.send()
        # Uploading another file must not make that draft-only file visible in the catalog.
        other = self.client.post(f'/app/cards/{self.card.pk}/icons/upload', {'file':SimpleUploadedFile('other.svg', SVG)}).json()['id']
        user, workspace = self.customer()
        page = self.client.get(f'/templates/{self.item.pk}/preview')
        url = f'/app/templates/{self.item.pk}/icons/{original.pk}'
        self.assertContains(page, url)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'<svg', b''.join(response.streaming_content))
        self.assertEqual(self.client.get(f'/app/templates/{self.item.pk}/icons/{other}').status_code, 404)
        self.assertEqual(self.client.get(f'/app/icon-assets/{original.pk}').status_code, 404)
        self.client.logout()
        public_icon = self.client.get(url)
        self.assertEqual(public_icon.status_code, 200)
        public_icon.close()
        self.assertEqual(self.client.get(f'/app/templates/{self.item.pk}/icons/{other}').status_code, 404)
        self.client.force_login(user)
        self.client.post('/app/templates', {'template_id':self.item.pk})
        card = Card.objects.get(workspace=workspace)
        button = card.draft['buttons'][0]
        self.assertEqual(button['value'], 'https://t.me/demo_lawyer')
        self.assertNotEqual(button['icon']['customAssetId'], str(original.pk))
        copied = ButtonIconAsset.objects.get(pk=button['icon']['customAssetId'])
        self.assertEqual(copied.workspace, workspace)
        response = self.client.get(f'/app/icon-assets/{copied.pk}')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'<svg', b''.join(response.streaming_content))

    def test_photo_gallery_snapshot_retains_files_and_uses_shared_photos_for_customers(self):
        self.assertEqual(self.client.post('/app/assets', {'card_id':self.card.pk,'draft_version':1,'target':'avatar','image':photo()}).status_code, 303)
        self.card.refresh_from_db()
        avatar = self.card.draft['avatarAssetId']
        self.assertEqual(self.client.post(f'/app/cards/{self.card.pk}/content-media', {'draft_version':self.card.draft_version,'operation':'gallery','file':photo()}).status_code, 302)
        self.send()
        shared = deepcopy(self.item.published)
        self.assertIn('avatar', shared['images'])
        self.assertEqual(len(shared['carousel']['photos']), 1)
        # Removing it from the author's draft must preserve the catalog preview.
        from cards.asset_cleanup import cleanup_unused_assets
        self.card.refresh_from_db()
        self.card.draft.pop('avatarAssetId')
        self.card.save()
        cleanup_unused_assets(self.card.workspace_id)
        self.assertTrue(Asset.objects.filter(pk=avatar).exists())
        user, workspace = self.customer()
        url = f'/app/templates/{self.item.pk}/assets/{avatar}'
        self.assertContains(self.client.get(f'/templates/{self.item.pk}/preview'), f"/template-photos/{shared['images']['avatar']}.webp")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(b''.join(response.streaming_content))
        self.client.post('/app/templates', {'template_id':self.item.pk})
        card = Card.objects.get(workspace=workspace)
        self.assertNotIn('avatarAssetId', card.draft)
        self.assertEqual(card.draft['design']['images'], shared['images'])
        self.assertEqual(self.client.get(f"/template-photos/{shared['images']['avatar']}.webp").status_code, 200)

    def test_new_card_copies_complete_snapshot_and_only_contacts_need_changing(self):
        from cards.blocks import upload_pdf
        from cards.images import private_storage
        document = upload_pdf(self.admin, self.card.pk, self.card.draft_version,
                              SimpleUploadedFile('price.pdf', b'%PDF-1.4\nprice\n%%EOF'))
        self.card.refresh_from_db()
        content = deepcopy(self.card.draft)
        content.update(
            name='Байер', title='Персональный байер', company='Студия покупок', bio='Помогу заказать товары', phone='+79001234567',
            buttonLayout='tiles', buttons=[{'kind':'phone','label':'Позвонить','value':'+79001234567'}],
            textBlocks=[{'id':'text-1234abcd','type':'disclosure','title':'Что можно заказать?',
                         'text':'Одежду, обувь и аксессуары'}],
            blockSettings={'text-1234abcd':{'opacity':60,'style':{'variant':'glass','fontSize':28,'textColor':'#abcdef','backgroundOpacity':45}}},
            blockTitles={'carousel':'Наши покупки','business':'Когда работаем','contacts':''},
            business={'status':'По записи','timezone':'Europe/Moscow',
                      'hours':[{'day':0,'open':'09:00','close':'18:00'}],'background':'#eeeeee'},
            map={'title':'Наш офис','address':'Ростов-на-Дону'},
            videos=[{'url':'https://www.youtube.com/watch?v=dQw4w9WgXcQ'}],
            typography={'font':'lora','fields':{'bio':{'fontSize':20,'runs':[{'start':0,'end':6,'fontWeight':'bold'}]}}},
            layout={'order':['identity','text-1234abcd','contacts','business','map','document'],
                    'containers':{'contacts':{'mode':'cells'}},
                    'buttons':{'0':{'shape':'circle','cells':{'width':2,'height':1,'column':0,'row':0}}}},
        )
        content['document']['label'] = 'Условия заказа'
        save_card(self.admin, self.card.pk, self.card.draft_version, content)
        self.send()
        user, workspace = self.customer()
        response = self.client.post('/app/templates', {'template_id':self.item.pk})
        card = Card.objects.get(workspace=workspace)
        self.assertEqual(response['Location'], f'/app/cards/{card.pk}/edit')
        expected = deepcopy(self.item.published_content)
        expected['design'] = {**self.item.published, 'sourceId':str(self.item.pk),
                              'sourceVersion':self.item.published_version,'sourceName':self.item.name}
        expected['document']['assetId'] = card.draft['document']['assetId']
        self.assertEqual(card.draft, expected)
        copied = Asset.objects.get(pk=card.draft['document']['assetId'], workspace=workspace)
        self.assertNotEqual(copied.pk, document.pk)
        with private_storage().open(copied.object_key, 'rb') as stream:
            self.assertEqual(stream.read(), b'%PDF-1.4\nprice\n%%EOF')
        # Replace just the contacts, then save and publish the otherwise intact copy.
        changed = deepcopy(card.draft)
        changed['phone'] = changed['buttons'][0]['value'] = '+79007654321'
        user.email_verified_at = timezone.now()
        user.save(update_fields=['email_verified_at'])
        save_card(user, card.pk, card.draft_version, changed)
        card.refresh_from_db()
        publish_card(user, card.pk, card.draft_version)
        card.refresh_from_db()
        self.assertEqual(card.published_revision.content, changed)
        self.assertEqual(card.draft, changed)
        self.item.refresh_from_db()
        self.assertEqual(self.item.published_content['buttons'][0]['value'], '+79001234567')
        public = self.client.get(f'/c/{card.public_id}')
        self.assertContains(public, 'Что можно заказать?')
        self.assertContains(public, 'Одежду, обувь и аксессуары')
        self.assertContains(public, 'Ростов-на-Дону')

    def test_applying_template_to_existing_card_keeps_customer_identity_and_contacts(self):
        self.save_buttons([{'kind':'phone','label':'Телефон','value':'+79001234567'}])
        self.send()
        user, workspace = self.customer()
        card = create_card(user)
        content = deepcopy(card.draft)
        content.update(name='Моя визитка', title='Моя должность', company='Моя компания', bio='Мой текст', buttonLayout='tiles',
                       buttons=[{'kind':'email','label':'Почта','value':'own@example.test'}])
        save_card(user, card.pk, card.draft_version, content)
        card.refresh_from_db()
        response = self.client.post(f'/app/cards/{card.pk}/templates',
                                   {'template_id':self.item.pk,'draft_version':card.draft_version})
        self.assertEqual(response.status_code, 303)
        card.refresh_from_db()
        for field in ('name','title','company','bio','buttons'):
            self.assertEqual(card.draft[field], content[field])

    def test_existing_card_receives_all_template_styles_and_retains_contact_values(self):
        self.save_buttons([{'kind':'phone','label':'Позвонить','value':'+79001234567',
                            'style':{'variant':'glass','backgroundOpacity':40,'radius':26}}])
        self.card.draft.update(
            textBlocks=[{'id':'text-1234abcd','type':'disclosure','title':'Каталог','text':'Товары'}],
            blockSettings={'text-1234abcd':{'opacity':55,'style':{'fontSize':30,'textColor':'#abcdef','variant':'glass'}}},
            blockTitles={'contacts':'Контакты'},
            typography={'font':'lora','fields':{'name':{'fontSize':28,'color':'#123456'}}})
        self.card.save()
        self.send()
        user, workspace = self.customer()
        target = create_card(user)
        content = deepcopy(target.draft)
        content.update(name='Моё имя',buttonLayout='tiles',buttons=[{'kind':'phone','label':'Мой телефон','value':'+79991234567',
            'style':{'variant':'outline'}}],typography={'font':'oswald'},blockSettings={'bio':{'opacity':10}},
            textBlocks=[{'id':'text-abcdef12','type':'disclosure','title':'Мои условия','text':'Моё содержимое'}],
            blockTitles={'contacts':'Связаться со мной'})
        save_card(user,target.pk,target.draft_version,content)
        target.refresh_from_db()
        response = self.client.post(f'/app/cards/{target.pk}/templates', {'template_id':self.item.pk,'draft_version':target.draft_version})
        self.assertEqual(response.status_code,303)
        target.refresh_from_db()
        self.assertEqual(target.draft['textBlocks'],content['textBlocks'])
        self.assertEqual(target.draft['blockTitles'],content['blockTitles'])
        self.assertEqual(target.draft['typography'],self.item.published_content['typography'])
        self.assertEqual(target.draft['blockSettings']['text-abcdef12'],self.item.published_content['blockSettings']['text-1234abcd'])
        self.assertNotIn('text-1234abcd',target.draft['blockSettings'])
        self.assertEqual(target.draft['buttons'][0]['style'],self.item.published_content['buttons'][0]['style'])
        self.assertEqual(target.draft['buttons'][0]['value'],'+79991234567')
        self.assertEqual(target.draft['name'],'Моё имя')

    def test_restyling_preserves_media_content_groups_actions_and_button_kinds(self):
        self.save_buttons([
            {'kind':'phone','label':'Sample phone','value':'+79001234567','style':{'radius':26}},
            {'kind':'telegram','label':'Sample social','value':'https://t.me/template_sample','style':{'variant':'glass','backgroundOpacity':45}}],
            {'buttons':{'0':{'shape':'circle'},'1':{'shape':'rounded'}}})
        self.card.draft.update(
            textBlocks=[{'id':'text-11111111','type':'disclosure','title':'SAMPLE ONLY','text':'TEMPLATE CONTENT ONLY'},
                        {'id':'text-22222222','type':'elements','title':'SAMPLE FILES','text':'','items':[
                            {'id':'item-11111111','kind':'link','label':'Sample link','url':'https://example.com/template'}]}],
            blockSettings={'text-11111111':{'style':{'variant':'glass','fontSize':30}}},
            buttonSettings={'save':{'label':'SAMPLE LABEL','style':{'variant':'glass'}}},
            primaryAction={'kind':'phone','label':'SAMPLE ACTION','target':'+79001234567'},
            daisy={'label':'SAMPLE DAISY','items':[]})
        self.card.save();self.send()
        user,workspace=self.customer();target=create_card(user)
        images={key:str(Asset.objects.create(workspace=workspace,object_key=key+'.webp',kind='image',bytes=100,width=80,height=80).pk)
                for key in ('backgroundAssetId','avatarAssetId','headerAssetId')}
        image=images['avatarAssetId']
        content=deepcopy(target.draft)
        content.update(**images,name='My name',buttonLayout='tiles',buttons=[
            {'kind':'telegram','label':'My Telegram','value':'https://t.me/my_account'},
            {'kind':'phone','label':'My phone','value':'+79991234567','extension':'123'}],
            galleryAssetIds=[image],mediaLinks={image:'https://example.com/my-photo'},
            textBlocks=[{'id':'text-aaaaaaaa','type':'disclosure','title':'My terms','text':'My own terms'},
                        {'id':'text-bbbbbbbb','type':'elements','title':'My group','text':'','items':[
                            {'id':'item-aaaaaaaa','kind':'button','buttonIndex':1,'label':''},
                            {'id':'item-bbbbbbbb','kind':'image','assetId':image,'label':'My photo','action':{'kind':'block','target':'text-aaaaaaaa'}},
                            {'id':'item-cccccccc','kind':'link','label':'My link','url':'https://example.com/my-link'}]}],
            blockSettings={'text-aaaaaaaa':{'collapsible':True},'text-bbbbbbbb':{'collapsible':False}},
            buttonSettings={'save':{'label':'MY SAVE LABEL'}},
            primaryAction={'kind':'phone','label':'My action','target':'+79997654321'},
            layout={'order':['contacts','text-bbbbbbbb','text-aaaaaaaa'],
                    'avatarCrop':{'x':20,'y':70,'zoom':2},'coverPosition':{'x':25,'y':40}},
            typography={'fields':{'text-aaaaaaaa':{'runs':[{'start':0,'end':2,'href':'https://example.com/my-terms'}]}}})
        save_card(user,target.pk,target.draft_version,content);target.refresh_from_db()
        assets=Asset.objects.filter(workspace=workspace).count()
        response=self.client.post(f'/app/cards/{target.pk}/templates',{'template_id':self.item.pk,'draft_version':target.draft_version})
        self.assertEqual(response.status_code,303);target.refresh_from_db()
        for key in (*images,'name','galleryAssetIds','mediaLinks','textBlocks','primaryAction'):
            self.assertEqual(target.draft[key],content[key],key)
        self.assertNotIn('daisy',target.draft)
        self.assertEqual(target.draft['buttonSettings']['save']['label'],'MY SAVE LABEL')
        self.assertEqual(target.draft['buttonSettings']['save']['style'],{'variant':'glass'})
        self.assertEqual(target.draft['buttons'][0]['style'],self.item.published_content['buttons'][1]['style'])
        self.assertEqual(target.draft['buttons'][1]['style'],self.item.published_content['buttons'][0]['style'])
        for before,after in zip(content['buttons'],target.draft['buttons']):
            for key in ('kind','label','value','extension'):
                self.assertEqual(before.get(key),after.get(key))
        self.assertEqual(target.draft['layout']['buttons']['0']['shape'],'rounded')
        for key in ('order','avatarCrop','coverPosition'):
            self.assertEqual(target.draft['layout'][key],content['layout'][key])
        self.assertEqual(target.draft['blockSettings']['text-aaaaaaaa']['style'],{'variant':'glass','fontSize':30})
        self.assertFalse(target.draft['blockSettings']['text-bbbbbbbb']['collapsible'])
        self.assertNotIn('text-11111111',target.draft['blockSettings'])
        self.assertEqual(target.draft['typography']['fields']['text-aaaaaaaa']['runs'],content['typography']['fields']['text-aaaaaaaa']['runs'])
        self.assertEqual(Asset.objects.filter(workspace=workspace).count(),assets)
        page=self.client.get(f'/app/cards/{target.pk}/edit')
        self.assertContains(page,'My own terms')
        self.assertNotContains(page,'TEMPLATE CONTENT ONLY')

    def test_restyling_empty_card_does_not_import_sample_elements_or_shared_photos(self):
        self.save_buttons([{'kind':'phone','label':'Sample','value':'+79001234567'}])
        self.card.draft.update(textBlocks=[{'id':'text-11111111','type':'disclosure','title':'Example','text':'Example text'}],
            daisy={'label':'Example','items':[]})
        self.card.save();self.send()
        from cards.models import TemplatePhoto
        shared=TemplatePhoto.objects.create(name='Existing photo',image=b'preserved-photo')
        user,workspace=self.customer();target=create_card(user)
        # Images inherited from a previous template also belong to this card's content.
        content=deepcopy(target.draft)
        content['design']=deepcopy(DEFAULT)
        content['design']['images']={'avatar':str(shared.pk),'background':str(shared.pk)}
        content['design']['carousel']={'photos':[str(shared.pk)],'visible':1,'height':240,'autoplay':False,'interval':3}
        save_card(user,target.pk,target.draft_version,content);target.refresh_from_db()
        self.client.post(f'/app/cards/{target.pk}/templates',{'template_id':self.item.pk,'draft_version':target.draft_version})
        target.refresh_from_db()
        self.assertNotIn('buttons',target.draft)
        self.assertNotIn('textBlocks',target.draft)
        self.assertNotIn('daisy',target.draft)
        self.assertEqual(target.draft['design']['images'],content['design']['images'])
        self.assertEqual(target.draft['design']['carousel']['photos'],[str(shared.pk)])

    def test_failed_icon_copy_rolls_back_document_and_card(self):
        from cards.blocks import upload_pdf
        from cards.images import private_storage
        upload_pdf(self.admin, self.card.pk, self.card.draft_version,
                   SimpleUploadedFile('price.pdf', b'%PDF-1.4\n%%EOF'))
        original = self.client.post(f'/app/cards/{self.card.pk}/icons/upload',
                                   {'file':SimpleUploadedFile('scale.svg', SVG)}).json()['id']
        self.save_buttons([{'kind':'phone','label':'Телефон','value':'+79001234567',
                            'icon':{'source':'custom','customAssetId':original}}])
        self.send()
        user, workspace = self.customer()
        ButtonIconAsset.objects.bulk_create([
            ButtonIconAsset(workspace=workspace, object_key=f'old/{i}', mime='image/svg+xml', bytes=1)
            for i in range(100)])
        response = self.client.post('/app/templates', {'template_id':self.item.pk})
        self.assertEqual(response['Location'], '/app/templates')
        self.assertFalse(Card.objects.filter(workspace=workspace).exists())
        self.assertFalse(Asset.objects.filter(workspace=workspace).exists())
        self.assertFalse((Path(private_storage().location) / str(workspace.pk)).exists()
                         and list((Path(private_storage().location) / str(workspace.pk)).iterdir()))

    def test_permissions_stale_send_and_explicit_shared_media_confirmation(self):
        self.assertEqual(self.client.post(f'/control/template-cards/{self.card.pk}/publish', self.metadata(shared_media='')).status_code, 422)
        self.assertEqual(self.client.post(f'/control/template-cards/{self.card.pk}/publish', self.metadata(draft_version=99)).status_code, 409)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'draft')
        other = User.objects.create_superuser('second-admin@example.test', 'password')
        self.client.force_login(other)
        self.assertEqual(self.client.get(f'/app/cards/{self.card.pk}/edit').status_code, 200)
        self.save_buttons([{'kind':'email','label':'Почта','value':''}])
        self.send()
        user, workspace = self.customer()
        for url in [f'/app/cards/{self.card.pk}/edit', f'/control/templates/{self.item.pk}/flexible', f'/control/template-cards/{self.card.pk}/publish']:
            self.assertIn(self.client.post(url, self.metadata()).status_code, [302,404])

    def test_legacy_design_opens_flexible_editor_only_after_explicit_post(self):
        legacy = CardTemplate.objects.create(name='Старое оформление', draft=deepcopy(DEFAULT), published=deepcopy(DEFAULT), status='published', published_version=1)
        page = self.client.get(f'/control/templates/{legacy.pk}')
        self.assertContains(page, 'Открыть редактор визитки')
        self.assertFalse(Card.objects.filter(template=legacy).exists())
        response = self.client.post(f'/control/templates/{legacy.pk}/flexible')
        card = Card.objects.get(template=legacy)
        self.assertEqual(response['Location'], f'/app/cards/{card.pk}/edit')
        self.assertEqual(card.draft['design'], DEFAULT)
