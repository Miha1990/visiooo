import json
from copy import deepcopy

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.template.loader import render_to_string

from cards.forms import CardForm
from cards.services import save_card, publish_card
from cards.validation import validate_content
from cards.templatetags.card_tags import block_title
from tests import test_visual_editor as fixtures


class BlockTitlesTests(TestCase):
    setUp = fixtures.VisualEditorTests.setUp

    def form(self, **extra):
        return CardForm.for_card(self.card, {'draft_version':self.card.draft_version,
            'name':'Байер', 'template':'classic', 'accent':'#2457db', 'bio':'Подбор товаров',
            'work_status':'Заказы онлайн', 'work_timezone':'Europe/Moscow', **extra})

    def test_titles_save_publish_delete_and_preserve_block_content(self):
        titles = {'bio':'О моей работе', 'business':'Когда заказать?', 'save':'Сохраните мои контакты',
                  'carousel':'Товары <img src=x>', 'contacts':'Связаться'}
        form = self.form(block_titles=json.dumps(titles))
        self.assertTrue(form.is_valid(), form.errors)
        save_card(self.user, self.card.pk, self.card.draft_version, form.content)
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft['blockTitles'], titles)
        self.assertEqual(json.loads(CardForm.for_card(self.card).initial['block_titles']), titles)
        publish_card(self.user, self.card.pk, self.card.draft_version)
        page = self.client.get(f'/c/{self.card.public_id}')
        self.assertContains(page, 'О моей работе');self.assertContains(page, 'Когда заказать?')
        self.assertContains(page, 'Подбор товаров');self.assertContains(page, 'Заказы онлайн')
        legacy = self.form();self.assertTrue(legacy.is_valid(), legacy.errors)
        self.assertEqual(legacy.content['blockTitles'], titles)
        form = self.form(block_titles=json.dumps({'bio':'', 'business':''}))
        self.assertTrue(form.is_valid(), form.errors)
        save_card(self.user, self.card.pk, self.card.draft_version, form.content)
        self.card.refresh_from_db()
        self.assertContains(self.client.get(f'/c/{self.card.public_id}'), 'Когда заказать?')
        publish_card(self.user, self.card.pk, self.card.draft_version)
        page = self.client.get(f'/c/{self.card.public_id}')
        self.assertNotContains(page, 'Когда заказать?');self.assertContains(page, 'Заказы онлайн')
        self.assertContains(page, 'data-block-title="business" data-title-default="Режим работы" hidden')

    def test_inherited_titles_can_be_changed_hidden_and_restored_for_every_block(self):
        keys = ['cover','avatar','logo','identity','bio','save','contacts','socials','carousel','video',
                'document','map','business','daisy','primaryAction','text-a1234567']
        content = deepcopy(self.card.draft)
        for key in keys:
            self.assertIn('Исходное', block_title({}, content, key, 'Исходное'))
            content['blockTitles'] = {key:'Новое <img src=x>'}
            validate_content(content)
            html = block_title({}, content, key, 'Исходное')
            self.assertIn('Новое &lt;img src=x&gt;', html);self.assertNotIn('<img src=x>', html)
            content['blockTitles'][key] = ''
            self.assertIn(' hidden', block_title({}, content, key, 'Исходное'))
            content['blockTitles'] = {}
        inherited = render_to_string('cards/carousel.html', {'content':{'design':{'carousel':{'title':'Избранные проекты'}}}})
        self.assertIn('>Избранные проекты</span>', inherited)
        changed = render_to_string('cards/carousel.html', {'content':{'design':{'carousel':{'title':'Избранные проекты'}},'blockTitles':{'carousel':'Услуги'}}})
        self.assertIn('>Услуги</span>', changed)
        for titles in ({'unknown':'x'}, {'bio':'a'*121}, {'map':'two\nlines'}, {'video':None}, {'save':'bad\x7f'}):
            content['blockTitles'] = titles
            with self.subTest(titles=titles),self.assertRaises(ValidationError):validate_content(content)

    def test_shortening_a_formatted_title_does_not_block_saving(self):
        content = deepcopy(self.card.draft)
        content['blockTitles'] = {'carousel':'Избранные проекты'}
        content['typography'] = {'fields':{'carouselTitle':{'color':'#123456', 'runs':[{'start':10,'end':17,'color':'#abcdef'}]}}}
        save_card(self.user, self.card.pk, self.card.draft_version, content);self.card.refresh_from_db()
        form = self.form(block_titles=json.dumps({'carousel':'Фото'}))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.content['typography']['fields']['carouselTitle']['runs'], [])
        self.assertEqual(form.content['typography']['fields']['carouselTitle']['color'], '#123456')
