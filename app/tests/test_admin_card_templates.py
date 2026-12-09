from copy import deepcopy

from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings

from accounts.models import User
from billing.models import Subscription
from cards.designs import DEFAULT
from cards.models import Card, CardAddress, CardTemplate
from workspaces.models import Membership, Workspace


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AdminCardTemplateTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('templates-admin@example.test', 'test-password')
        self.client.force_login(self.admin)

    def customer(self):
        user = User.objects.create_user('templates-customer@example.test', 'test-password')
        workspace = Workspace.objects.create(owner=user)
        Membership.objects.create(user=user, workspace=workspace)
        Subscription.objects.create(workspace=workspace)
        self.client.force_login(user)
        return workspace

    def published_template(self):
        return CardTemplate.objects.create(name='Авторский шаблон', draft=deepcopy(DEFAULT),
                                           published=deepcopy(DEFAULT), status='published', published_version=1)

    def test_admin_creation_without_workspace_subscription_or_public_card(self):
        for path in ['/admin/cards/card/add/', '/admin/cards/cardtemplate/add/']:
            self.assertRedirects(self.client.get(path), '/control/templates/new', fetch_redirect_response=False)
        self.assertContains(self.client.get('/admin/'), '/admin/cards/card/add/')
        self.assertContains(self.client.get('/control/templates/new'), 'Перейти к редактору')
        self.assertEqual(self.client.post('/control/templates/new', {'name': '  Для мастера  '}).status_code, 303)
        item = CardTemplate.objects.get()
        self.assertEqual(item.name, 'Для мастера')
        self.assertEqual(item.status, 'draft')
        self.assertFalse(item.published)
        card = Card.objects.get(template=item)
        self.assertEqual(card.status, 'draft')
        self.assertIsNone(card.published_revision_id)
        self.assertFalse(Subscription.objects.get(workspace=card.workspace).is_active)
        self.assertContains(self.client.get(f'/app/cards/{card.pk}/edit'), 'Отправить в шаблоны')
        self.assertEqual(self.client.get(f'/control/templates/{item.pk}')['Location'], f'/app/cards/{card.pk}/edit')

    def test_creation_checks_permission_and_input_and_does_not_mutate_on_get(self):
        self.client.get('/control/templates/new')
        self.assertFalse(CardTemplate.objects.exists())
        self.assertEqual(self.client.post('/control/templates/new', {'name': '   '}).status_code, 422)
        self.assertFalse(CardTemplate.objects.exists())
        self.admin.is_superuser = False
        self.admin.save()
        self.assertEqual(self.client.get('/control/templates/new').status_code, 403)
        self.assertEqual(self.client.post('/control/templates/new', {'name': 'Forbidden'}).status_code, 403)
        self.assertEqual(self.client.get('/admin/cards/card/add/').status_code, 403)
        self.admin.user_permissions.add(Permission.objects.get(codename='change_cardtemplate'))
        self.assertEqual(self.client.post('/control/templates/new', {'name': 'Forbidden'}).status_code, 403)

    def test_customer_creates_independent_draft_from_published_snapshot(self):
        item = self.published_template()
        item.draft['accent'] = '#174a72'
        item.save()
        workspace = self.customer()
        response = self.client.get('/app/templates')
        self.assertContains(response, item.name)
        self.assertContains(response, f'/templates/{item.pk}')
        self.assertContains(self.client.get(f'/templates/{item.pk}'), 'Использовать шаблон')
        response = self.client.post('/app/templates', {'template_id': item.pk})
        card = Card.objects.get(workspace=workspace)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response['Location'], f'/app/cards/{card.pk}/edit')
        self.assertEqual(card.status, 'draft')
        self.assertIsNone(card.published_revision_id)
        self.assertEqual(card.draft['name'], 'Новая визитка')
        self.assertNotIn('phone', card.draft)
        self.assertEqual(card.draft['accent'], DEFAULT['accent'])
        self.assertEqual(card.draft['design']['sourceId'], str(item.pk))
        snapshot = deepcopy(card.draft)
        item.published['accent'] = '#174a72'
        item.status = 'archived'
        item.save()
        card.refresh_from_db()
        self.assertEqual(card.draft, snapshot)
        self.assertContains(self.client.get(f'/app/cards/{card.pk}/edit'), item.name)
        self.assertContains(self.client.get('/app/menu'), '/templates')
        self.assertContains(self.client.get('/app/cards'), '/app/templates')

    def test_catalog_hides_unavailable_templates_and_checks_quota(self):
        item = self.published_template()
        hidden = CardTemplate.objects.create(name='Скрытый черновик', draft=deepcopy(DEFAULT))
        workspace = self.customer()
        self.assertNotContains(self.client.get('/app/templates'), hidden.name)
        for value in [hidden.pk, 'invalid']:
            self.assertEqual(self.client.post('/app/templates', {'template_id': value}).status_code, 404)
        self.assertFalse(Card.objects.exists())
        self.client.post('/app/templates', {'template_id': item.pk})
        response = self.client.post('/app/templates', {'template_id': item.pk})
        self.assertEqual(response.status_code, 303)
        self.assertContains(self.client.get(response['Location']), 'Доступно визиток: 1.')
        self.assertEqual(Card.objects.filter(workspace=workspace).count(), 1)
        self.assertEqual(CardAddress.objects.count(), 1)

    def test_invalid_snapshot_rolls_back_card_and_address_and_requires_login(self):
        item = self.published_template()
        item.published = {'invalid': True}
        item.save()
        self.customer()
        self.assertEqual(self.client.post('/app/templates', {'template_id': item.pk}).status_code, 303)
        self.assertFalse(Card.objects.exists())
        self.assertFalse(CardAddress.objects.exists())
        self.client.logout()
        self.assertEqual(self.client.get('/app/templates').status_code, 302)

    def test_admin_sends_template_to_customer_catalog_without_publication(self):
        self.client.post('/control/templates/new', {'name': 'Студия мастера', 'description': 'Контакты в одном месте'})
        item = CardTemplate.objects.get()
        workspace = self.customer()
        self.assertNotContains(self.client.get('/app/templates'), item.name)
        self.client.force_login(self.admin)
        card = item.editing_card
        data = dict(name=item.name, description=item.description, category='',
                    draft_version=card.draft_version, shared_media='yes')
        response = self.client.post(f'/control/template-cards/{card.pk}/publish', data)
        self.assertEqual(response.status_code, 303, response.content)
        item.refresh_from_db()
        self.assertEqual(item.status, 'published')
        self.assertFalse(Card.objects.filter(template__isnull=True).exists())
        self.assertEqual(Workspace.objects.count(), 2)
        self.client.force_login(workspace.owner)
        self.assertContains(self.client.get('/app/templates'), item.name)
        self.client.post('/app/templates', {'template_id': item.pk})
        self.assertEqual(Card.objects.get(template__isnull=True).workspace, workspace)
