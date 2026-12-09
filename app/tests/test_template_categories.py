from copy import deepcopy
from urllib.parse import urlencode

from django.test import TestCase, override_settings

from cards.designs import DEFAULT
from cards.models import CardTemplate
from tests import test_visual_editor as fixtures


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class TemplateCategoryTests(TestCase):
    setUp = fixtures.VisualEditorTests.setUp

    def templates(self):
        self.user.is_staff = False
        self.user.is_superuser = False
        self.user.save(update_fields=['is_staff', 'is_superuser'])
        entries = []
        for name, category, status in (
            ('Байер', 'Услуги', 'published'), ('Дизайнер', 'Услуги', 'published'),
            ('Адвокат', 'Юристы', 'published'), ('Закрытый образец', 'Скрытая категория', 'draft')):
            entries.append(CardTemplate.objects.create(name=name, category=category, status=status,
                            draft=deepcopy(DEFAULT), published=deepcopy(DEFAULT), published_version=1))
        return entries

    def test_customer_editor_has_published_categories_above_the_card_without_mutating_draft(self):
        entries = self.templates()
        design = deepcopy(DEFAULT)
        design.update(sourceId=str(entries[0].pk), sourceName=entries[0].name, sourceVersion=1)
        self.card.draft['design'] = design
        self.card.save()
        before = deepcopy(self.card.draft)
        page = self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertContains(page, 'aria-label="Категории шаблонов визиток"')
        self.assertNotContains(page, 'Скрытая категория')
        navigation = page.context['template_categories']
        self.assertEqual([item['label'] for item in navigation], ['Все', 'Услуги', 'Юристы'])
        self.assertEqual([item['label'] for item in navigation if item['active']], ['Услуги'])
        self.assertIn(urlencode({'category': 'Юристы'}), navigation[-1]['url'])
        html = page.content.decode()
        self.assertLess(html.index('data-template-categories'), html.index('class="phone-preview"'))
        self.card.refresh_from_db()
        self.assertEqual(self.card.draft, before)

    def test_catalog_filters_by_category_and_preserves_target_card(self):
        self.templates()
        for path in ('/app/templates', f'/app/cards/{self.card.pk}/templates'):
            page = self.client.get(path, {'category': 'Услуги'})
            self.assertEqual([entry['item'].name for entry in page.context['items']], ['Байер', 'Дизайнер'])
            self.assertEqual(page.context['selected_category'], 'Услуги')
            self.assertEqual([item['label'] for item in page.context['template_categories'] if item['active']], ['Услуги'])
            self.assertNotContains(page, 'Закрытый образец')
            self.assertEqual(page.context['card'].pk if page.context['card'] else None,
                             self.card.pk if '/cards/' in path else None)
        page = self.client.get('/app/templates')
        self.assertEqual(len(page.context['items']), 3)

    def test_catalog_limits_rendered_previews_and_keeps_category_when_paging(self):
        for index in range(13):
            CardTemplate.objects.create(name=f'Образец {index:02}',category='Услуги',status='published',
                published=deepcopy(DEFAULT),published_version=1,draft={'private':'large draft'})
        seen=[]
        for number,expected in [(1,6),(2,6),(3,1)]:
            response=self.client.get('/app/templates',{'category':'Услуги','page':number})
            self.assertEqual(len(response.context['items']),expected)
            self.assertEqual(response.context['catalog_page'].number,number)
            for entry in response.context['items']:
                self.assertIn('draft',entry['item'].get_deferred_fields())
                seen.append(entry['item'].pk)
            if number<3:
                self.assertIn(urlencode({'category':'Услуги'}),response.context['next_page_url'])
        self.assertEqual(len(set(seen)),13)

    def test_public_catalog_and_detail_show_only_published_templates(self):
        entries = self.templates()
        self.client.logout()
        page = self.client.get('/templates')
        self.assertContains(page, f'/templates/{entries[0].pk}/preview')
        self.assertContains(page, f'/templates/{entries[0].pk}')
        self.assertNotContains(page, entries[-1].name)
        detail = self.client.get(f'/templates/{entries[0].pk}')
        self.assertContains(detail, 'Использовать шаблон')
        self.assertContains(detail, '/accounts/login?next=')
        preview = self.client.get(f'/templates/{entries[0].pk}/preview')
        self.assertContains(preview, 'contact-card')
        self.assertEqual(preview['X-Frame-Options'], 'SAMEORIGIN')
        self.assertNotContains(preview, 'data-cookie-notice')
        for suffix in ('', '/preview'):
            self.assertEqual(self.client.get(f'/templates/{entries[-1].pk}{suffix}').status_code, 404)
        self.assertEqual(self.client.post('/templates').status_code, 405)

    def test_template_detail_keeps_existing_card_target_and_version(self):
        entry = self.templates()[0]
        detail = self.client.get(f'/templates/{entry.pk}', {'card': self.card.pk})
        self.assertContains(detail, f'action="/app/cards/{self.card.pk}/templates"')
        self.assertContains(detail, f'name="draft_version" value="{self.card.draft_version}"')
