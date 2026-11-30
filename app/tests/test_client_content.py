from copy import deepcopy
import json
from django.test import TestCase, Client
from django.core.files.uploadedfile import SimpleUploadedFile
from cards.forms import CardForm
from cards.models import CardTemplate
from cards.designs import DEFAULT, editor_design
from cards.services import save_card, publish_card
from tests import test_visual_editor as fixtures
from tests.test_images import photo


class ClientContentTests(TestCase):
    setUp = fixtures.VisualEditorTests.setUp

    def customer(self):
        self.user.is_staff=False;self.user.is_superuser=False;self.user.save()

    def layout(self):
        design=editor_design(deepcopy(DEFAULT));design['hidden']=[]
        save_card(self.user,self.card.pk,self.card.draft_version,{**self.card.draft,'design':design})
        self.card.refresh_from_db()
        return design

    def post_media(self,operation,**extra):
        self.card.refresh_from_db()
        return self.client.post(f'/app/cards/{self.card.pk}/content-media',{'draft_version':self.card.draft_version,'operation':operation,**extra})

    def form_data(self,**extra):
        self.card.refresh_from_db()
        return {'draft_version':self.card.draft_version,'name':'Клиент','template':'design' if self.card.draft.get('design') else 'classic',
                'accent':self.card.draft['accent'],'links':'',**extra}

    def test_customer_cannot_open_or_post_visual_editor(self):
        self.customer()
        response=self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertNotContains(response,'Визуальный редактор:')
        self.assertContains(response,'Карусель товаров и фотографий')
        self.assertContains(response,'name="video_url"')
        self.assertEqual(self.client.get(self.url).status_code,403)
        self.assertEqual(self.client.post(self.url,{'content':'{}','draft_version':1}).status_code,403)

    def test_client_form_preserves_layout_and_ignores_forged_design(self):
        design=self.layout();self.customer()
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',self.form_data(video_url='https://youtu.be/dQw4w9WgXcQ',
            video_title='Моя работа',map_address='Ростов-на-Дону, Зорге 27',pdf_label='Скачать прайс',design='{"blocks":[]}',accent='#000000'))
        self.assertEqual(response.status_code,303)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['design'],design)
        self.assertEqual(self.card.draft['accent'],'#000000')
        self.assertEqual(self.card.draft['video']['title'],'Моя работа')
        self.assertEqual(self.card.draft['map']['address'],'Ростов-на-Дону, Зорге 27')
        self.assertEqual(self.card.draft['document']['label'],'Скачать прайс')

    def test_address_edit_keeps_existing_point_until_address_changes(self):
        place = {'address':'Ростов-на-Дону, Зорге 27', 'latitude':47.2, 'longitude':39.7}
        save_card(self.user, self.card.pk, self.card.draft_version, {**self.card.draft, 'map':place})
        self.card.refresh_from_db()
        response = self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertNotContains(response, 'Широта')
        self.assertNotContains(response, 'Долгота')
        self.assertContains(response, 'card-map-editor.js')
        data = self.form_data(map_address=place['address'], map_latitude=47.2, map_longitude=39.7)
        form = CardForm(data, card=self.card)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.content['map'], place)
        data['map_address'] = 'Москва, Тверская 1'
        form = CardForm(data, card=self.card)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.content['map'], {'address':data['map_address']})
        data.update(map_latitude=55.757, map_longitude=37.615, map_point_address=data['map_address'])
        form = CardForm(data, card=self.card)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.content['map'], {'address':data['map_address'], 'latitude':55.757, 'longitude':37.615})

    def test_custom_map_heading_saves_and_empty_title_shows_only_icon(self):
        from django.template.loader import render_to_string
        response = self.client.post(f'/app/cards/{self.card.pk}/edit', self.form_data(
            map_address='Москва, Тверская 1', map_title='Наш офис'))
        self.assertEqual(response.status_code, 303)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['map']['title'], 'Наш офис')
        html = render_to_string('cards/media_blocks.html', {'block':'map', 'content':self.card.draft})
        self.assertIn('>Наш офис</span>', html)
        response = self.client.post(f'/app/cards/{self.card.pk}/edit', self.form_data(
            map_address='Москва, Тверская 1', map_title=''))
        self.assertEqual(response.status_code, 303)
        self.card.refresh_from_db()
        html = render_to_string('cards/media_blocks.html', {'block':'map', 'content':self.card.draft})
        self.assertIn('data-map-title hidden', html)
        self.assertIn('class="card-map-icon"', html)
        self.assertNotIn('Как нас найти', html)

    def test_empty_blocks_omitted_from_public_design(self):
        self.layout();publish_card(self.user,self.card.pk,self.card.draft_version)
        response=Client().get(f'/c/{self.card.public_id}')
        for key in ('cover','avatar','bio','contacts','socials','carousel','video','document','map'):
            self.assertNotContains(response,f'data-design-block="{key}"')
        self.assertNotContains(response,'data-preview="title"');self.assertNotContains(response,'Добавьте PDF')
        self.assertNotContains(response,'Показать карту');self.assertContains(response,'data-design-block="identity"')

    def test_customer_uploads_removes_and_reorders_gallery_and_pdf(self):
        self.layout();self.customer()
        for _ in range(2):self.assertEqual(self.post_media('gallery',file=photo()).status_code,302)
        self.card.refresh_from_db();ids=self.card.draft['galleryAssetIds'][:]
        self.post_media('earlier',asset_id=ids[1]);self.card.refresh_from_db()
        self.assertEqual(self.card.draft['galleryAssetIds'],ids[::-1])
        self.post_media('remove_photo',asset_id=ids[0]);self.card.refresh_from_db()
        self.assertEqual(self.card.draft['galleryAssetIds'],[ids[1]])
        self.post_media('pdf',file=SimpleUploadedFile('price.pdf',b'%PDF-1.4\n%%EOF'))
        self.card.refresh_from_db();self.assertTrue(self.card.draft['document']['assetId'])
        publish_card(self.user,self.card.pk,self.card.draft_version)
        response=Client().get(f'/c/{self.card.public_id}')
        self.assertContains(response,'data-design-block="carousel"');self.assertContains(response,'data-design-block="document"')
        self.post_media('remove_pdf');self.card.refresh_from_db();self.assertNotIn('assetId',self.card.draft['document'])

    def test_document_is_an_independent_movable_block_in_tiles_after_save_and_publish(self):
        from cards.client_content import block_has_content
        self.post_media('gallery',file=photo())
        self.post_media('pdf',file=SimpleUploadedFile('document.pdf',b'%PDF-1.4\n%%EOF'))
        order=['carousel','document','identity','contacts']
        for designed in (False,True):
            if designed:self.layout()
            response=self.client.post(f'/app/cards/{self.card.pk}/edit',self.form_data(
                builder_mode='tiles',button_items='[]',layout_data=json.dumps({'order':order})))
            self.assertEqual(response.status_code,303,response.content)
            self.card.refresh_from_db()
            self.assertEqual(self.card.draft['layout']['order'],order)
            self.assertTrue(block_has_content(self.card.draft,'document'))
            publish_card(self.user,self.card.pk,self.card.draft_version)
            page=Client().get(f'/c/{self.card.public_id}')
            marker='data-design-block' if designed else 'data-content-block'
            self.assertContains(page,f'{marker}="document"')
            self.assertContains(page,f'{marker}="carousel"')
            self.assertContains(page,json.dumps({'order':order}))

    def test_multiple_gallery_photos_save_together_and_respect_admin_limit(self):
        from cards.models import CardBlockSettings, Asset
        self.layout();self.customer()
        version=self.card.draft_version
        response=self.post_media('gallery',file=[photo(),photo(),photo()])
        self.assertEqual(response.status_code,302)
        self.card.refresh_from_db()
        ids=self.card.draft['galleryAssetIds']
        self.assertEqual(len(ids),3);self.assertEqual(len(set(ids)),3)
        self.assertEqual(self.card.draft_version,version+1)
        CardBlockSettings.objects.update_or_create(pk=1,defaults={'carousel_limit':4})
        self.post_media('gallery',file=[photo(),photo()]);self.card.refresh_from_db()
        self.assertEqual(self.card.draft['galleryAssetIds'],ids)
        self.assertEqual(Asset.objects.filter(workspace=self.space).count(),3)

    def test_drag_order_saves_exact_owned_gallery_and_returns_current_version(self):
        self.layout();self.customer()
        self.post_media('gallery',file=[photo(),photo(),photo()]);self.card.refresh_from_db()
        ids=self.card.draft['galleryAssetIds'];version=self.card.draft_version;order=[ids[2],ids[0],ids[1]]
        response=self.client.post(f'/app/cards/{self.card.pk}/content-media',{'draft_version':version,'operation':'reorder_gallery','order':json.dumps(order)},HTTP_ACCEPT='application/json')
        self.assertEqual(response.status_code,200);self.assertEqual(response.json(),{'version':version+1,'gallery':order})
        self.card.refresh_from_db();self.assertEqual(self.card.draft['galleryAssetIds'],order)
        for invalid in ([ids[0]]*3,ids[:2],[*ids[:2],'00000000-0000-0000-0000-000000000000'],{},[{}]*3):
            response=self.client.post(f'/app/cards/{self.card.pk}/content-media',{'draft_version':self.card.draft_version,'operation':'reorder_gallery','order':json.dumps(invalid)},HTTP_ACCEPT='application/json')
            self.assertEqual(response.status_code,400);self.card.refresh_from_db();self.assertEqual(self.card.draft['galleryAssetIds'],order)
        response=self.client.post(f'/app/cards/{self.card.pk}/content-media',{'draft_version':version,'operation':'reorder_gallery','order':json.dumps(ids)},HTTP_ACCEPT='application/json')
        self.assertEqual(response.status_code,409)
        response=self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertContains(response,'data-gallery-remove');self.assertContains(response,'data-gallery-reorder')
        self.assertNotContains(response,'>Раньше</button>');self.assertNotContains(response,'>Позже</button>')
        response=self.client.post(f'/app/cards/{self.card.pk}/content-media',{'draft_version':self.card.draft_version,'operation':'remove_photo','asset_id':ids[0]},HTTP_ACCEPT='application/json')
        self.assertEqual(response.status_code,200);self.assertEqual(response.json()['gallery'],[ids[2],ids[1]])

    def test_bad_file_rolls_back_the_entire_gallery_batch(self):
        from pathlib import Path
        from django.conf import settings
        from cards.models import Asset
        self.layout();self.customer()
        version=self.card.draft_version
        self.post_media('gallery',file=[photo(),SimpleUploadedFile('broken.jpg',b'not an image',content_type='image/jpeg')])
        self.card.refresh_from_db()
        self.assertFalse(self.card.draft.get('galleryAssetIds'))
        self.assertEqual(self.card.draft_version,version)
        self.assertFalse(Asset.objects.filter(workspace=self.space).exists())
        self.assertEqual(list(Path(settings.PRIVATE_MEDIA_ROOT).rglob('*.webp')),[])
    def test_templates_control_available_content_blocks(self):
        design=self.layout();design['hidden']=['video','map','document','carousel']
        save_card(self.user,self.card.pk,self.card.draft_version,{**self.card.draft,'design':design})
        self.customer();response=self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertNotContains(response,'name="video_url"');self.assertNotContains(response,'Карусель товаров и фотографий')
        count=self.card.draft_version
        self.post_media('gallery',file=photo());self.card.refresh_from_db()
        self.assertNotIn('galleryAssetIds',self.card.draft)

    def test_builtin_templates_show_only_filled_media(self):
        self.customer()
        self.client.post(f'/app/cards/{self.card.pk}/edit',self.form_data(video_url='https://youtu.be/dQw4w9WgXcQ'))
        self.card.refresh_from_db();publish_card(self.user,self.card.pk,self.card.draft_version)
        response=Client().get(f'/c/{self.card.public_id}')
        self.assertContains(response,'<iframe',count=1);self.assertNotContains(response,'data-load-embed')
        self.assertNotContains(response,'Добавьте фотографии');self.assertNotContains(response,'class="contact-cover"')
