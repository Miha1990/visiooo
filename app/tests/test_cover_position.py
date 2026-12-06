import json
from copy import deepcopy
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, Client, override_settings
from django.utils import timezone
from cards.forms import CardForm
from cards.models import Card
from cards.services import publish_card
from cards.validation import validate_content
from cards.templatetags.card_tags import cover_position
from tests import test_flexible_templates as fixtures
from tests.test_images import photo


class CoverPositionSchemaTests(SimpleTestCase):
    def test_positions_are_bounded_integer_percentages_and_old_cards_keep_center(self):
        content={'schemaVersion':1,'name':'Анна','template':'classic','accent':'#2457db','links':[]}
        validate_content(content)
        self.assertEqual(cover_position(content),'')
        for position in [{'x':0,'y':100},{'x':50,'y':50},{'x':100,'y':0}]:
            value={**content,'layout':{'coverPosition':position}}
            validate_content(value)
            self.assertIn(f"--cover-position-x:{position['x']}%",cover_position(value))
        for position in [{'x':-1,'y':50},{'x':101,'y':50},{'x':50,'y':100.5},{'x':50}, {'x':True,'y':50},{'x':'50','y':50}]:
            with self.subTest(position=position),self.assertRaises(ValidationError):
                validate_content({**content,'layout':{'coverPosition':position}})


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class CoverPositionFlowTests(TestCase):
    setUp=fixtures.FlexibleTemplateTests.setUp
    metadata=fixtures.FlexibleTemplateTests.metadata
    send=fixtures.FlexibleTemplateTests.send
    customer=fixtures.FlexibleTemplateTests.customer

    def test_editor_save_template_copy_and_public_card_keep_cover_position(self):
        response=self.client.post('/app/assets',{'card_id':self.card.pk,'draft_version':1,'target':'header','image':photo(size=(600,900))})
        self.assertEqual(response.status_code,303,response.content)
        self.card.refresh_from_db()
        form=CardForm.for_card(self.card);data={name:form[name].value() or '' for name in form.fields}
        layout=deepcopy(self.card.draft.get('layout',{}));layout['coverPosition']={'x':40,'y':85}
        data['layout_data']=json.dumps(layout)
        response=self.client.post(f'/app/cards/{self.card.pk}/edit',data)
        self.assertEqual(response.status_code,303,response.content)
        self.card.refresh_from_db();self.assertEqual(self.card.draft['layout']['coverPosition'],layout['coverPosition'])
        page=self.client.get(f'/app/cards/{self.card.pk}/edit')
        self.assertContains(page,'card-cover-position.js');self.assertContains(page,'--cover-position-y:85%')
        self.send();user,workspace=self.customer()
        self.assertEqual(self.client.post('/app/templates',{'template_id':self.item.pk}).status_code,303)
        card=Card.objects.get(workspace=workspace)
        self.assertEqual(card.draft['layout']['coverPosition'],layout['coverPosition'])
        user.email_verified_at=timezone.now();user.save(update_fields=['email_verified_at'])
        publish_card(user,card.pk,card.draft_version)
        page=Client().get(f'/c/{card.public_id}')
        self.assertContains(page,'--cover-position-x:40%');self.assertContains(page,'--cover-position-y:85%')
