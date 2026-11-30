from copy import deepcopy
import json
from django.test import TestCase, SimpleTestCase
from cards.designs import DEFAULT
from cards.forms import CardForm
from cards.models import CardTemplate
from cards.template_cards import start_editor
from cards.button_builder import clean_buttons
from cards.validation import VALIDATOR
from tests import test_flexible_templates as fixtures
from tests.test_images import photo


class TemplateMediaEditorTests(TestCase):
    setUp=fixtures.FlexibleTemplateTests.setUp

    def legacy(self):
        design=deepcopy(DEFAULT)
        item=CardTemplate.objects.create(name='Старый шаблон',draft=design,published=deepcopy(design),published_version=1)
        return start_editor(self.admin,item)

    def test_old_templates_expose_photo_video_and_address_without_changing_get(self):
        card=self.legacy();before=deepcopy(card.draft)
        response=self.client.get(f'/app/cards/{card.pk}/edit')
        for text in ('data-builder-media="carousel"','name="video_url"','name="video_items"','name="map_address"','card-map-editor.js',
                     'data-design-block="carousel"','data-design-block="video"','data-design-block="map"'):
            self.assertContains(response,text)
        card.refresh_from_db();self.assertEqual(card.draft,before)

    def test_template_can_save_video_carousel_address_and_button_font(self):
        card=self.legacy();form=CardForm.for_card(card)
        data={name:form[name].value() or '' for name in form.fields}
        videos=[{'url':'https://youtu.be/aqz-KE-bpKQ','title':'Второе видео','embedUrl':''}]
        style={'fontSize':18,'textWrap':'nowrap'}
        data.update(video_url='https://youtu.be/jfKfPfyJRdk',video_title='Первое видео',video_items=json.dumps(videos),
                    map_title='Наш офис',map_address='Ростов-на-Дону, Зорге 5',map_point_address='Ростов-на-Дону, Зорге 5',
                    map_latitude='47.2',map_longitude='39.6',builder_mode='tiles',
                    button_items=json.dumps([{'kind':'phone','label':'Записаться на консультацию','value':'+79289091817','style':style}]))
        response=self.client.post(f'/app/cards/{card.pk}/edit',data)
        self.assertEqual(response.status_code,303,response.content)
        card.refresh_from_db()
        self.assertEqual(len(card.draft['videos']),2)
        self.assertEqual(card.draft['map']['latitude'],47.2)
        self.assertEqual(card.draft['buttons'][0]['style'],style)
        self.assertTrue({'carousel','video','map'} <= set(card.draft['design']['blocks']))
        self.assertFalse({'carousel','video','map'} & set(card.draft['design']['hidden']))
        page=self.client.get(f'/app/cards/{card.pk}/edit')
        self.assertContains(page,'--custom-button-font-size:18px')
        self.assertContains(page,'data-button-text-wrap="nowrap"')

    def test_gallery_upload_is_allowed_for_a_template_with_no_original_carousel(self):
        card=self.legacy()
        response=self.client.post(f'/app/cards/{card.pk}/content-media',{'draft_version':card.draft_version,'operation':'gallery','file':photo()})
        self.assertEqual(response.status_code,302,response.content)
        card.refresh_from_db()
        self.assertEqual(len(card.draft['galleryAssetIds']),1)
        self.assertIn('carousel',card.draft['design']['blocks'])
        self.assertNotIn('carousel',card.draft['design']['hidden'])


class ButtonFontTests(SimpleTestCase):
    def test_font_size_and_wrap_are_validated_and_preserved(self):
        button={'kind':'phone','label':'Записаться на консультацию','value':'+79289091817','style':{'fontSize':18,'textWrap':'nowrap'}}
        self.assertEqual(clean_buttons([button])[0]['style'],button['style'])
        content={'schemaVersion':1,'name':'Анна','template':'classic','accent':'#2457db','links':[]}
        for style in ({'fontSize':7},{'fontSize':49},{'fontSize':'18px'},{'textWrap':'anything'}):
            self.assertTrue(list(VALIDATOR.iter_errors({**content,'buttons':[{**button,'style':style}]})))
