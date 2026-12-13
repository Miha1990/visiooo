import json
import uuid
from unittest.mock import patch
from copy import deepcopy
from datetime import timedelta
from django.core.cache import caches
from django.core.exceptions import ValidationError
from django.test import TestCase, SimpleTestCase, Client, override_settings
from django.utils import timezone
from accounts.models import User
from workspaces.models import Workspace, Membership
from billing.models import Subscription
from cards.models import Card, CardChatSettings, CardChatThread, CardChatMessage, CardChatImage
from cards.chat_models import default_chatbot
from cards.chatbot import normalize_trigger, validate_chatbot, chatbot_reply, sanitize_answer, RICH_PREFIX
from cards.services import create_card, publish_card
from tests.test_images import photo


def configured_bot():
    bot = default_chatbot()
    bot['rules'] = [
        {'id':'delivery','triggers':['доставка','ёлка'],'answer':'Доставляем за 7 дней','enabled':True},
        {'id':'express','triggers':['срочная доставка'],'answer':'За 2 дня','enabled':True},
        {'id':'hidden','triggers':['секрет'],'answer':'Не показывать','enabled':False}]
    return bot


class ChatbotTests(SimpleTestCase):
    def test_keywords_whole_words_longest_phrase_and_normalization(self):
        bot = configured_bot()
        for text, answer in [('Как ДОСТАВКА?!','Доставляем за 7 дней'),('Нужна срочная доставка','За 2 дня'),
                             ('Про елку','fallback'),('Что за ЕЛКА?','Доставляем за 7 дней'),
                             ('доставками','fallback'),('секрет','fallback')]:
            self.assertEqual(chatbot_reply(bot,text)['answer'],bot['fallback'] if answer == 'fallback' else answer)
        self.assertEqual(normalize_trigger('  ＡＢＣ, ЁЖ  '),'abc еж')
        self.assertEqual(normalize_trigger('👍🏽'),normalize_trigger('👍'))

    def test_duplicate_triggers_and_limits(self):
        bot = configured_bot()
        bot['rules'][1]['triggers'] = ['ДОСТАВКА!']
        with self.assertRaises(ValidationError): validate_chatbot(bot)
        bot = configured_bot()
        bot['rules'] *= 34
        with self.assertRaises(ValidationError): validate_chatbot(bot)
        for message in ['',None,'a'*1001]:
            with self.assertRaises(ValidationError): chatbot_reply(configured_bot(),message)

    def test_article_sanitization_and_plain_text(self):
        answer = sanitize_answer(RICH_PREFIX + '<p style="text-align:center;position:fixed" onclick="alert(1)">Текст <b>ответа</b></p>'
                                 '<script>alert(1)</script><svg><a>bad</a></svg>'
                                 '<a href="javascript:alert(1)" data-chat-button="true">Плохо</a>'
                                 '<a href="https://example.test/" data-chat-button="true">Заказать</a>'
                                 '<img src="https://tracking.test/1"><img src="/chat-images/00000000-0000-0000-0000-000000000000.webp" onerror="x">')
        self.assertNotIn('onclick',answer)
        self.assertNotIn('javascript:',answer)
        self.assertNotIn('alert',answer)
        self.assertNotIn('position:',answer)
        self.assertNotIn('tracking.test',answer)
        self.assertIn('text-align:center',answer)
        self.assertIn('rel="noopener noreferrer"',answer)
        self.assertIn('data-chat-button="true"',answer)
        self.assertEqual(sanitize_answer('<b>обычный текст</b>'),'<b>обычный текст</b>')
        for value in [RICH_PREFIX+'<script>x</script>', 'x'*4001, RICH_PREFIX+'<p>'+'x'*4001+'</p>']:
            with self.assertRaises(ValidationError): sanitize_answer(value)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class CardChatTests(TestCase):
    def setUp(self):
        for cache in caches.all(): cache.clear()
        self.owner = User.objects.create_user('chat@example.test','password',email_verified_at=timezone.now())
        self.workspace = Workspace.objects.create(owner=self.owner)
        Membership.objects.create(workspace=self.workspace,user=self.owner)
        self.sub = Subscription.objects.create(workspace=self.workspace,status='active',paid_until=timezone.now()+timedelta(days=10))
        self.card = create_card(self.owner)
        publish_card(self.owner,self.card.pk,self.card.draft_version)
        self.client.force_login(self.owner)
        self.base = '/app'
        self.public = f'/c/{self.card.public_id}/chat'
        self.visitor = Client(enforce_csrf_checks=True)

    def enable(self):
        self.workspace.chat_enabled = True
        self.workspace.save(update_fields=['chat_enabled'])
        return CardChatSettings.objects.create(workspace=self.workspace,config=configured_bot())

    @override_settings(AI_ENABLED=True)
    @patch('cards.ai_assistant.get_provider')
    def test_ollama_history_retry_keywords_and_handoff(self, provider):
        from cards.ai_provider import AIUnavailable
        from cards.ai_models import AccountAssistant, assistant_defaults
        from cards.ai_worker import process_one
        self.enable()
        config = assistant_defaults()
        config.update(enabled=True, mode='auto', business='Наши услуги')
        record = AccountAssistant.objects.create(workspace=self.workspace, config=config)
        generate = provider.return_value.generate_response
        generate.return_value = 'Ответ ИИ'
        key = str(uuid.uuid4())
        first = self.send('Что вы умеете?', key=key)
        self.assertEqual(first.status_code, 200)
        self.assertTrue(first.json()['aiPending'])
        generate.assert_not_called()
        process_one()
        self.assertEqual(self.visitor.get(self.public).json()['messages'][-1]['text'], 'Ответ ИИ')
        self.assertEqual(first.json()['status'], 'BOT')
        self.send('Что вы умеете?', key=key)
        generate.assert_called_once()
        self.send('Расскажите подробнее')
        process_one()
        self.assertIn('Что вы умеете?', [m['content'] for m in generate.call_args.args[0]])
        self.send('доставка')
        self.assertEqual(generate.call_count, 2)
        generate.side_effect = AIUnavailable()
        self.send('Новый вопрос')
        process_one()
        failed = self.visitor.get(self.public).json()
        self.assertEqual(failed['status'], 'WAITING')
        self.assertEqual(failed['messages'][-1]['text'], record.config['unavailable'])
        self.send('Ещё вопрос')
        process_one()
        self.assertEqual(generate.call_count, 4)

    def post(self,url,data,client=None):
        client = client or self.client
        csrf = client.cookies.get('csrftoken')
        return client.post(url,json.dumps(data),content_type='application/json',
                           HTTP_X_CSRFTOKEN=csrf.value if csrf else '')

    def send(self,message='доставка',key=None,client=None):
        client = client or self.visitor
        if 'visiooo_chat_visitor' not in client.cookies: self.assertEqual(client.get(self.public).status_code,200)
        return self.post(self.public,{'message':message,'requestId':key or str(uuid.uuid4()),'name':'Анна'},client)

    def test_disabled_option_is_invisible_and_all_routes_are_gated(self):
        for url in [self.base+'/chat',self.base+'/chats',self.base+'/chats/data',self.public]:
            self.assertEqual(self.client.get(url).status_code,404)
        self.assertEqual(self.post(self.base+'/chat/save',{'config':configured_bot(),'version':1}).status_code,404)
        for url in ['/app/cards',f'/app/cards/{self.card.pk}/edit',f'/c/{self.card.public_id}']:
            self.assertNotContains(self.client.get(url),'data-chat-')
        self.assertFalse(CardChatSettings.objects.exists())
        self.assertFalse(CardChatThread.objects.exists())

    def test_admin_can_enable_and_public_cache_updates_immediately(self):
        public = f'/c/{self.card.public_id}'
        self.assertNotContains(self.visitor.get(public),'data-public-chat')
        admin = User.objects.create_superuser('chat-admin@example.test','password')
        client = Client(); client.force_login(admin)
        response = client.post(f'/admin/workspaces/workspace/{self.workspace.pk}/change/',
                               {'name':self.workspace.name,'chat_enabled':'on','chat_access_until_0':'',
                                'chat_access_until_1':'','_save':'Сохранить'})
        self.assertEqual(response.status_code,302)
        from cards.ai_models import AccountAssistant
        self.assertTrue(AccountAssistant.objects.filter(workspace=self.workspace).exists())
        self.workspace.refresh_from_db(); self.assertTrue(self.workspace.chat_enabled)
        self.assertContains(client.get(f'/admin/accounts/user/{self.owner.pk}/change/'),'Подключён чат аккаунта')
        self.assertNotContains(client.get(f'/admin/cards/card/{self.card.pk}/change/'),'name="chat_enabled"')
        self.assertContains(self.visitor.get(public),'data-public-chat')
        self.assertContains(self.client.get('/app/cards'),'Диалоги аккаунта')
        Workspace.objects.filter(pk=self.workspace.pk).update(chat_enabled=False)
        self.assertNotContains(self.visitor.get(public),'data-public-chat')
        self.assertEqual(self.visitor.get(self.public).status_code,404)

    def test_settings_validate_preview_and_optimistic_version(self):
        self.enable()
        self.assertContains(self.client.get(self.base+'/chat'),'Кодовые слова')
        bot = configured_bot(); bot['rules'][0]['answer'] = 'Новый ответ'
        preview = self.post(self.base+'/chat/preview',{'config':bot,'message':'ДОСТАВКА!'})
        self.assertEqual(preview.json(),{'answer':'Новый ответ','matched':True})
        self.assertNotEqual(CardChatSettings.objects.get(workspace=self.workspace).config['rules'][0]['answer'],'Новый ответ')
        saved = self.post(self.base+'/chat/save',{'config':bot,'version':1})
        self.assertEqual(saved.json()['version'],2)
        self.assertEqual(self.post(self.base+'/chat/save',{'config':bot,'version':1}).status_code,409)
        bot['rules'][0]['triggers'] = []
        self.assertEqual(self.post(self.base+'/chat/save',{'config':bot,'version':2}).status_code,422)
        self.assertEqual(self.post(self.base+'/chat/save',[]).status_code,422)

    def test_bot_to_human_keyword_retry_manual_reply_close_and_reopen(self):
        self.enable()
        first = self.send().json()
        self.assertEqual(first['status'],'BOT')
        self.assertEqual(first['messages'][-1]['text'],'Доставляем за 7 дней')
        self.assertNotIn('rules',first['bot'])
        self.assertFalse(self.client.get(self.base+'/chats/data').json()['threads'])
        waiting = self.send('Неизвестный вопрос').json()
        self.assertEqual(waiting['status'],'WAITING')
        self.assertEqual(self.client.get(self.base+'/chats/data').json()['waiting'],1)
        url = self.base+'/chats/'+waiting['id']
        self.post(url,{'operation':'read','seq':waiting['lastSeq']})
        self.assertEqual(self.client.get(self.base+'/chats/data').json()['waiting'],1)
        self.assertEqual(self.send().json()['status'],'WAITING')
        waiting = self.send('Другой вопрос').json()
        reply = self.post(url,{'operation':'reply','message':'Здравствуйте, помогу!','requestId':str(uuid.uuid4())})
        self.assertEqual(reply.json()['status'],'ACTIVE')
        visitor = self.visitor.get(self.public).json()
        self.assertEqual(visitor['unreadCount'],1)
        self.post(self.public+'/read',{'seq':visitor['lastSeq']},self.visitor)
        self.assertEqual(self.visitor.get(self.public).json()['unreadCount'],0)
        # Prepared keyword replies preserve the conversation with the owner.
        manual = self.send().json()
        self.assertEqual(manual['status'],'ACTIVE')
        self.assertEqual(manual['messages'][-1]['role'],'BOT')
        self.assertEqual(manual['messages'][-1]['text'],'Доставляем за 7 дней')
        self.assertEqual(self.post(url,{'operation':'close','expectedLastSeq':waiting['lastSeq']}).status_code,409)
        closed = self.post(url,{'operation':'close','expectedLastSeq':manual['lastSeq']}).json()
        self.assertEqual(closed['status'],'CLOSED')
        self.assertEqual(self.send().json()['status'],'BOT')
        self.assertEqual(self.send('Нужна помощь').json()['status'],'WAITING')

    def test_reply_needed_is_independent_of_read_state_including_active_followups(self):
        self.enable();waiting=self.send('Нужна помощь').json();url=self.base+'/chats/'+waiting['id']
        self.assertTrue(waiting['needsReply']);summary=lambda:self.client.get('/app/chats/data?summary=1').json()
        self.assertEqual(summary()['unansweredCount'],1)
        self.post(url,{'operation':'read','seq':waiting['lastSeq']})
        self.assertEqual(summary()['unreadCount'],0);self.assertEqual(summary()['unansweredCount'],1)
        reply=self.post(url,{'operation':'reply','message':'Помогу','requestId':str(uuid.uuid4())}).json()
        self.assertFalse(reply['needsReply']);self.assertEqual(summary()['unansweredCount'],0)
        followup=self.send('Уточняю вопрос').json();self.assertEqual(followup['status'],'ACTIVE');self.assertTrue(followup['needsReply'])
        self.assertEqual(summary()['waiting'],0);self.assertEqual(summary()['unansweredCount'],1)
        self.assertTrue(self.client.get(url+'?before='+str(followup['lastSeq'])).json()['needsReply'])
        closed=self.post(url,{'operation':'close','expectedLastSeq':followup['lastSeq']}).json()
        self.assertFalse(closed['needsReply']);self.assertEqual(summary()['unansweredCount'],0)

    def test_attention_counts_unread_or_unanswered_conversations_once(self):
        self.enable()
        def count(expected):
            response=self.client.get('/app/chats/data?summary=1')
            self.assertEqual(response.json()['attentionCount'],expected)
            self.assertNotIn('threads',response.json())
            self.assertIn('no-store',response['Cache-Control'])
            self.assertEqual(self.client.get('/app/chats/data?status=CLOSED').json()['attentionCount'],expected)
        self.send('доставка');count(0)  # Bot-only conversations do not need the owner.
        first=self.send('Нужен человек').json();url='/app/chats/'+first['id'];count(1)
        self.send('Ещё вопрос');count(1)  # Several messages still mean one conversation.
        thread=CardChatThread.objects.get(pk=first['id'])
        self.post(url,{'operation':'read','seq':thread.last_seq});count(1)
        self.post(url,{'operation':'reply','message':'Помогу','requestId':str(uuid.uuid4())});count(0)
        new=self.send('Спасибо, ещё один вопрос').json();count(1)
        self.post(url,{'operation':'read','seq':new['lastSeq']});count(1)  # Read but unanswered ACTIVE thread.
        other=Client(enforce_csrf_checks=True)
        self.send('Второй посетитель',client=other);count(2)
        self.post(url,{'operation':'close','expectedLastSeq':new['lastSeq']});count(1)
        self.assertContains(self.client.get('/app/cards'),'class="client-chat-badge"')

    def test_unread_notifications_clear_on_read_while_pending_reply_stays_separate(self):
        self.enable()
        first=self.send('Вопрос').json();url='/app/chats/'+first['id']
        self.send('Детали'); latest=self.send('Ещё детали').json()
        def listing(status=''):
            return self.client.get('/app/chats/data?status='+status).json()
        data=listing('UNREAD')
        self.assertEqual(data['unreadCount'],3)
        self.assertEqual(data['threads'][0]['unreadCount'],3)
        self.assertTrue(data['threads'][0]['needsReply'])
        self.post(url,{'operation':'read','seq':1})
        self.assertEqual(listing()['unreadCount'],2)
        self.post(url,{'operation':'read','seq':latest['lastSeq']})
        data=listing('UNREAD');self.assertEqual(data['unreadCount'],0);self.assertEqual(data['threads'],[])
        pending=listing('UNANSWERED');self.assertEqual(len(pending['threads']),1)
        self.assertTrue(pending['threads'][0]['needsReply'])
        self.assertEqual(pending['threads'][0]['unreadCount'],0)
        self.post(url,{'operation':'reply','message':'Ответ','requestId':str(uuid.uuid4())})
        self.assertEqual(listing('UNANSWERED')['threads'],[])
        new=self.send('Новый вопрос').json()
        self.assertEqual(listing('UNREAD')['unreadCount'],1)
        # A late read acknowledgement cannot clear a newer message.
        self.post(url,{'operation':'read','seq':latest['lastSeq']})
        self.assertEqual(listing()['unreadCount'],1)
        self.post(url,{'operation':'close','expectedLastSeq':new['lastSeq']})
        self.assertEqual(listing()['unreadCount'],0)
        self.assertEqual(listing('UNANSWERED')['threads'],[])

    def test_unchanged_poll_skips_history_queries_and_invalidates_on_changes(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        record=self.enable(); first=self.send('Вопрос').json()
        thread=CardChatThread.objects.get(pk=first['id'])
        CardChatMessage.objects.bulk_create([CardChatMessage(thread=thread,seq=seq,role='VISITOR',text='Детали вопроса '*60) for seq in range(3,103)])
        thread.last_seq=102;thread.save()
        with CaptureQueriesContext(connection) as full_queries:
            full=self.visitor.get(self.public)
        token=full.json()['pollToken']
        with CaptureQueriesContext(connection) as light_queries:
            light=self.visitor.get(self.public+'?pollToken='+token)
        self.assertTrue(light.json()['unchanged'])
        self.assertNotIn('messages',light.json())
        self.assertNotIn('bot',light.json())
        self.assertLess(len(light.content),len(full.content)//20)
        self.assertEqual(len(full_queries)-len(light_queries),2)
        # Older history is always returned, even with a matching token.
        older=self.visitor.get(self.public+'?before=10&pollToken='+token).json()
        self.assertIn('messages',older);self.assertNotIn('unchanged',older)
        url='/app/chats/'+str(thread.pk)
        owner=self.client.get(url).json()
        self.assertTrue(self.client.get(url+'?pollToken='+owner['pollToken']).json()['unchanged'])
        self.post(url,{'operation':'read','seq':102})
        self.assertNotIn('unchanged',self.visitor.get(self.public+'?pollToken='+token).json())
        owner=self.client.get(url).json()
        self.post(url,{'operation':'reply','message':'Отвечаю','requestId':str(uuid.uuid4())})
        self.assertNotIn('unchanged',self.client.get(url+'?pollToken='+owner['pollToken']).json())
        current=self.visitor.get(self.public).json(); token=current['pollToken']
        record.config['title']='Новый помощник';record.save()
        self.assertEqual(self.visitor.get(self.public+'?pollToken='+token).json()['bot']['title'],'Новый помощник')
        # A token never bypasses current access checks.
        self.workspace.chat_enabled=False;self.workspace.save()
        self.assertEqual(self.visitor.get(self.public+'?pollToken='+token).status_code,404)

    def test_retry_deduplicates_both_sides_and_rejects_reuse(self):
        self.enable(); key = str(uuid.uuid4())
        first = self.send('Вопрос',key).json()
        self.assertEqual(self.send('Вопрос',key).json()['lastSeq'],first['lastSeq'])
        self.assertEqual(self.send('Другой вопрос',key).status_code,409)
        url = self.base+'/chats/'+first['id']; key = str(uuid.uuid4())
        body = {'operation':'reply','message':'Ответ','requestId':key}
        reply = self.post(url,body).json()
        self.assertEqual(self.post(url,body).json()['lastSeq'],reply['lastSeq'])
        self.assertEqual(CardChatMessage.objects.filter(role='OWNER').count(),1)

    def test_waiting_thread_answers_keywords_without_losing_owner_handoff(self):
        self.enable()
        waiting = self.send('Нужен владелец').json()
        # A legacy writer can leave the status and the notification flag out of sync.
        CardChatThread.objects.filter(pk=waiting['id']).update(handoff_notified=False)
        bot_count = CardChatMessage.objects.filter(role='BOT').count()
        for keyword in ['доставка', 'срочная доставка', 'ёлка']:
            response = self.send(keyword).json()
            self.assertEqual(response['status'], 'WAITING')
            self.assertEqual(response['messages'][-1]['role'], 'BOT')
        self.assertEqual(CardChatMessage.objects.filter(role='BOT').count(), bot_count + 3)
        self.assertTrue(CardChatThread.objects.get(pk=waiting['id']).handoff_notified)

    def test_owner_reply_preserves_handoff_for_a_legacy_active_thread(self):
        self.enable()
        waiting = self.send('Нужен владелец').json()
        CardChatThread.objects.filter(pk=waiting['id']).update(handoff_notified=False)
        response = self.post('/app/chats/'+waiting['id'], {
            'operation':'reply', 'message':'Здравствуйте!', 'requestId':str(uuid.uuid4()),
        })
        self.assertEqual(response.status_code, 200)
        thread = CardChatThread.objects.get(pk=waiting['id'])
        self.assertEqual(thread.status, 'ACTIVE')
        self.assertTrue(thread.handoff_notified)
        manual = self.send('доставка').json()
        self.assertEqual(manual['status'], 'ACTIVE')
        self.assertEqual(manual['messages'][-1]['role'], 'BOT')
        self.assertEqual(manual['messages'][-1]['text'], 'Доставляем за 7 дней')
        thread.refresh_from_db()
        self.assertTrue(thread.handoff_notified)
        self.assertTrue(thread.escalated)
        followup = self.send('Уточняю вопрос владельцу').json()
        self.assertEqual(followup['status'], 'ACTIVE')
        self.assertEqual(followup['messages'][-1]['role'], 'VISITOR')

    def test_handoff_notice_once_until_owner_closes_the_dialog(self):
        record=self.enable()
        first=self.send('Неизвестный вопрос').json()
        self.send('Дополнительные детали')
        self.send('доставка')
        self.send('Ещё один неизвестный вопрос')
        # Unknown follow-ups do not repeat the handoff notice; keywords still work.
        self.assertEqual(CardChatMessage.objects.filter(role='BOT',text=record.config['fallback']).count(),1)
        self.assertEqual(CardChatMessage.objects.filter(role='BOT').count(),2)
        self.assertEqual(CardChatMessage.objects.filter(role='BOT', text='Доставляем за 7 дней').count(),1)
        self.assertEqual(CardChatThread.objects.get(pk=first['id']).status,'WAITING')
        self.assertEqual(CardChatMessage.objects.filter(role='VISITOR').count(),4)
        current=self.visitor.get(self.public).json()
        self.post(self.base+'/chats/'+first['id'],{'operation':'close','expectedLastSeq':current['lastSeq']})
        self.send('Новая тема после завершения')
        self.send('Детали новой темы')
        self.assertEqual(CardChatMessage.objects.filter(role='BOT',text=record.config['fallback']).count(),2)

    def test_visitor_cookie_is_private_csrf_and_workspace_boundaries(self):
        self.enable(); data = self.send('Вопрос').json()
        cookie = self.visitor.cookies['visiooo_chat_visitor']
        self.assertTrue(cookie['httponly']); self.assertEqual(cookie['samesite'],'Lax')
        thread = CardChatThread.objects.get()
        self.assertNotEqual(thread.visitor_hash,cookie.value)
        other = Client(); self.assertIsNone(other.get(self.public).json()['id'])
        # A guessed conversation UUID cannot replace the visitor's cookie identity.
        self.assertIsNone(other.get(self.public+'?thread='+data['id']).json()['id'])
        self.assertEqual(self.visitor.post(self.public,json.dumps({'message':'test','requestId':str(uuid.uuid4())}),content_type='application/json').status_code,403)
        user = User.objects.create_user('other-chat@example.test','password')
        self.client.force_login(user)
        for url in [self.base+'/chat',self.base+'/chats/data',self.base+'/chats/'+data['id']]:
            self.assertEqual(self.client.get(url).status_code,404)

    def test_unpublished_blocked_and_expired_cards_have_no_public_chat(self):
        self.enable(); self.send('Вопрос')
        for changes in [{'blocked':True},{'status':'draft'}]:
            Card.objects.filter(pk=self.card.pk).update(**changes)
            self.assertEqual(self.visitor.get(self.public).status_code,404)
            self.assertEqual(self.send().status_code,404)
            Card.objects.filter(pk=self.card.pk).update(blocked=False,status='published')
        self.sub.paid_until = timezone.now()-timedelta(days=1); self.sub.save()
        self.assertEqual(self.visitor.get(self.public).status_code,404)

    def test_owner_can_disable_bot_without_losing_threads(self):
        settings = self.enable(); self.send('Вопрос')
        settings.config['enabled'] = False; settings.save()
        self.assertEqual(self.visitor.get(self.public).status_code,404)
        self.assertEqual(self.client.get(self.base+'/chats/data').json()['waiting'],1)
        self.assertTrue(CardChatThread.objects.exists())

    def test_account_settings_and_conversation_are_shared_between_cards(self):
        record = self.enable()
        other_card = create_card(self.owner)
        publish_card(self.owner,other_card.pk,other_card.draft_version)
        other_chat = f'/c/{other_card.public_id}/chat'
        data = self.send('доставка').json()
        same = self.visitor.get(other_chat).json()
        self.assertEqual(same['id'],data['id'])
        self.assertEqual(same['messages'],data['messages'])
        # A retry from another card is still the same account-wide request.
        key = str(uuid.uuid4())
        body = {'message':'доставка','requestId':key}
        first = self.post(self.public,body,self.visitor).json()
        repeated = self.post(other_chat,body,self.visitor).json()
        self.assertEqual(repeated['lastSeq'],first['lastSeq'])
        bot = configured_bot(); bot['rules'][0]['answer'] = 'Общий ответ'
        self.post('/app/chat/save',{'config':bot,'version':record.version})
        answer = self.post(other_chat,{'message':'доставка','requestId':str(uuid.uuid4())},self.visitor).json()
        self.assertEqual(answer['messages'][-1]['text'],'Общий ответ')
        self.assertEqual(CardChatSettings.objects.count(),1)
        self.assertEqual(CardChatThread.objects.count(),1)

    def test_account_access_expiry_and_pro_are_independent(self):
        self.enable(); self.send('Вопрос')
        Workspace.objects.filter(pk=self.workspace.pk).update(chat_access_until=timezone.now()-timedelta(seconds=1))
        self.assertNotContains(self.visitor.get(f'/c/{self.card.public_id}'),'data-public-chat')
        self.assertEqual(self.visitor.get(self.public).status_code,404)
        self.assertEqual(self.client.get('/app/chat').status_code,404)
        self.assertNotContains(self.client.get('/app/menu'),'Чат аккаунта')
        Workspace.objects.filter(pk=self.workspace.pk).update(chat_access_until=timezone.now()+timedelta(days=30))
        self.assertContains(self.visitor.get(f'/c/{self.card.public_id}'),'data-public-chat')
        self.sub.status = 'pending'; self.sub.save()
        # Public cards still require their own publication access, while the add-on
        # settings/history remain available for the independently granted account.
        self.assertEqual(self.visitor.get(self.public).status_code,404)
        self.assertEqual(self.client.get('/app/chat').status_code,200)
        self.assertEqual(self.client.get('/app/chats/data').json()['waiting'],1)

    def test_chat_survives_removal_of_source_card_and_works_without_cards(self):
        self.enable(); self.send('Вопрос')
        image = CardChatImage.objects.create(workspace=self.workspace,image=b'webp',bytes=4)
        self.card.delete()
        thread = CardChatThread.objects.get()
        self.assertIsNone(thread.card_id)
        self.assertEqual(thread.workspace,self.workspace)
        self.assertEqual(self.client.get('/app/chat').status_code,200)
        self.assertContains(self.client.get('/app/cards'),'Диалоги аккаунта')
        self.assertContains(self.client.get('/app/menu'),'Чат аккаунта')
        self.assertEqual(self.client.get('/app/chats/data').json()['waiting'],1)
        self.assertTrue(CardChatImage.objects.filter(pk=image.pk).exists())

    def test_legacy_card_links_redirect_to_account_routes(self):
        self.enable()
        legacy = f'/app/cards/{self.card.pk}'
        self.assertEqual(self.client.get(legacy+'/chat')['Location'],'/app/chat')
        self.assertEqual(self.client.get(legacy+'/chats')['Location'],'/app/chats')
        post = self.post(legacy+'/chat/save',{'config':configured_bot(),'version':1})
        self.assertEqual(post.status_code,307)
        self.assertEqual(post['Location'],'/app/chat/save')

    @override_settings(CUSTOM_DOMAINS_ENABLED=True, DOMAIN_IPV4='8.8.8.8', ALLOWED_HOSTS=['testserver','localhost'])
    def test_custom_domain_chat_and_cross_workspace_isolation(self):
        from domains.services import add_domain
        self.enable()
        binding = add_domain(self.owner,'chat.example.com',self.card)
        binding.state = 'active'
        binding.verified_at = binding.checked_at = timezone.now()
        binding.certificate_expires_at = timezone.now()+timedelta(days=60)
        binding.save()
        public = Client()
        self.assertContains(public.get('/',HTTP_HOST=binding.hostname),'data-public-chat')
        self.assertEqual(public.get(self.public,HTTP_HOST=binding.hostname).status_code,200)
        other = User.objects.create_user('cross@example.test','password',email_verified_at=timezone.now())
        workspace = Workspace.objects.create(owner=other)
        Membership.objects.create(workspace=workspace,user=other)
        Subscription.objects.create(workspace=workspace,status='active',paid_until=timezone.now()+timedelta(days=10))
        workspace.chat_enabled = True; workspace.save()
        card = create_card(other)
        publish_card(other,card.pk,card.draft_version)
        self.assertEqual(public.get(f'/c/{card.public_id}/chat',HTTP_HOST=binding.hostname).status_code,404)

    def test_account_chat_grant_is_not_part_of_templates(self):
        self.enable()
        from cards.models import CardTemplate
        from cards.designs import DEFAULT
        item = CardTemplate.objects.create(name='Образец',status='published',published_version=1,
            draft=deepcopy(DEFAULT),published=deepcopy(DEFAULT),published_content=deepcopy(self.card.draft))
        Card.objects.create(template=item,workspace=self.workspace,draft=deepcopy(self.card.draft))
        # A published snapshot contains only the card's authored blocks.
        self.assertNotIn('chat_enabled',item.published_content)
        self.client.post('/app/templates',{'template_id':item.pk})
        created = Card.objects.filter(workspace=self.workspace,template__isnull=True).exclude(pk=self.card.pk).get()
        self.assertTrue(created.workspace.chat_available)
        self.assertNotIn('chat_enabled',created.draft)

    def test_pagination_rate_limit_and_read_clamping(self):
        self.enable(); self.send('Вопрос')
        thread = CardChatThread.objects.get()
        CardChatMessage.objects.bulk_create([CardChatMessage(thread=thread,seq=i,role='OWNER',text=str(i)) for i in range(3,109)])
        thread.last_seq = 108; thread.save()
        page = self.visitor.get(self.public).json()
        self.assertEqual(len(page['messages']),100); self.assertTrue(page['hasOlder'])
        older = self.visitor.get(self.public+'?before='+str(page['messages'][0]['seq'])).json()
        self.assertEqual(older['messages'][0]['seq'],1)
        self.assertFalse(older['hasOlder'])
        self.post(self.public+'/read',{'seq':999},self.visitor)
        thread.refresh_from_db(); self.assertEqual(thread.visitor_read,108)
        self.assertEqual(self.visitor.get(self.public+'?before=bad').status_code,422)
        for _ in range(29): self.assertEqual(self.send().status_code,200)
        self.assertEqual(self.send().status_code,429)

    def test_image_upload_ownership_and_rich_answer_snapshot(self):
        self.enable()
        response = self.client.post(self.base+'/chat/images',{'file':photo()})
        self.assertEqual(response.status_code,201)
        image = CardChatImage.objects.get()
        bot = configured_bot()
        bot['rules'][0]['answer'] = RICH_PREFIX + f'<p>Смотрите</p><img src="{response.json()["url"]}"><a data-chat-button="true" href="https://example.test/">Каталог</a>'
        self.assertEqual(self.post(self.base+'/chat/save',{'version':1,'config':bot}).status_code,200)
        self.send()
        original_answer = CardChatMessage.objects.get(role='BOT').text
        bot['rules'][0]['answer'] = 'Другой ответ'
        self.post(self.base+'/chat/save',{'version':2,'config':bot})
        self.assertEqual(CardChatMessage.objects.get(role='BOT').text,original_answer)
        self.assertEqual(self.visitor.get(response.json()['url']).status_code,200)
        bot['rules'][0]['answer'] = RICH_PREFIX + '<img src="/chat-images/00000000-0000-0000-0000-000000000000.webp">'
        self.assertEqual(self.post(self.base+'/chat/save',{'version':3,'config':bot}).status_code,422)
        Workspace.objects.filter(pk=self.workspace.pk).update(chat_enabled=False)
        self.assertEqual(self.visitor.get(response.json()['url']).status_code,404)
