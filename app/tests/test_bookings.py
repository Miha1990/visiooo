from datetime import datetime, timedelta
import json
import uuid
from unittest.mock import patch
from zoneinfo import ZoneInfo
from django.core.cache import caches
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, Client, override_settings, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone
from accounts.models import User
from billing.models import Subscription
from cards.forms import CardForm
from cards.models import Card, CardRevision
from cards.services import create_card, publish_card, save_card, Conflict
from workspaces.models import Workspace, Membership, BookingSlot, BookingSettings, Appointment, PushDevice, PushDelivery
from workspaces.booking import reserve, cancel, create_slots, available_slots, queue_reminders, reschedule
from tests.test_push_notifications import browser_subscription
from workspaces.push import clean_subscription, send_pending


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class BookingTests(TestCase):
    def setUp(self):
        for cache in caches.all(): cache.clear()
        self.owner=User.objects.create_user('master@example.test','password',email_verified_at=timezone.now())
        self.workspace=Workspace.objects.create(owner=self.owner,push_booking=True,push_reminder=True)
        Membership.objects.create(workspace=self.workspace,user=self.owner)
        self.sub=Subscription.objects.create(workspace=self.workspace,status='active',paid_until=timezone.now()+timedelta(days=10))
        self.config=BookingSettings.objects.create(workspace=self.workspace,enabled=True,notice_minutes=0)
        self.card=create_card(self.owner)
        draft={**self.card.draft,'bookingEnabled':True}
        save_card(self.owner,self.card.pk,self.card.draft_version,draft);self.card.refresh_from_db()
        publish_card(self.owner,self.card.pk,self.card.draft_version)
        self.slot=BookingSlot.objects.create(workspace=self.workspace,start=timezone.now()+timedelta(days=1),end=timezone.now()+timedelta(days=1,hours=1))
        self.device=PushDevice.objects.create(workspace=self.workspace,**clean_subscription(browser_subscription()))
        self.url=f'/c/{self.card.public_id}/booking'
        self.client.force_login(self.owner)
        self.visitor=Client(enforce_csrf_checks=True)

    def post(self,data,client=None,url=None):
        client=client or self.visitor;url=url or self.url
        client.get(url+'?format=json')
        return client.post(url,json.dumps(data),content_type='application/json',HTTP_X_CSRFTOKEN=client.cookies['csrftoken'].value)

    def body(self,**changes):
        return {'slot':str(self.slot.pk),'name':'Анна','phone':'+7 (999) 123-45-67','comment':'Короткая стрижка','requestId':str(uuid.uuid4()),'consent':True,**changes}

    def reserve(self,**changes):
        return reserve(self.workspace,self.slot.pk,'Анна','+79991234567','',uuid.uuid4(),**changes)

    def test_public_reservation_private_payload_and_idempotency(self):
        response=self.visitor.get(self.url+'?format=json')
        self.assertEqual(response.status_code,200);self.assertEqual(response.json()['slots'][0]['id'],str(self.slot.pk))
        self.assertIn('no-store',response['Cache-Control'])
        body=self.body();first=self.post(body)
        self.assertEqual(first.status_code,200)
        self.assertEqual(self.post(body).json(),first.json())
        self.assertEqual(Appointment.objects.count(),1);self.assertEqual(PushDelivery.objects.filter(kind='booking').count(),1)
        self.assertEqual(self.post({**body,'phone':'+78881234567'}).status_code,409)
        self.assertEqual(self.post(self.body()).status_code,409)
        data=self.visitor.get(self.url+'?format=json').json()
        self.assertEqual(data['slots'],[]);self.assertNotIn('Анна',json.dumps(data,ensure_ascii=False))
        push=PushDelivery.objects.get();self.assertNotIn(body['phone'],json.dumps(push.payload));self.assertNotIn('стрижка',json.dumps(push.payload,ensure_ascii=False))

    def test_csrf_required_and_contact_validation(self):
        self.assertEqual(self.visitor.post(self.url,json.dumps(self.body()),content_type='application/json').status_code,403)
        for changes in [{'consent':False},{'phone':'javascript:alert(1)'},{'name':''},{'name':None},{'comment':[]},{'name':'a\nb'},{'comment':'x'*501},{'slot':'invalid'},{'requestId':'bad'}]:
            self.assertEqual(self.post(self.body(**changes)).status_code,422,changes)
        self.assertFalse(Appointment.objects.exists())

    def test_calendar_dates_include_busy_days_without_exposing_contacts(self):
        zone=ZoneInfo(self.config.timezone)
        day=lambda value: timezone.localtime(value,zone).date().isoformat()
        booked=self.reserve()
        closed=BookingSlot.objects.create(workspace=self.workspace,start=self.slot.start+timedelta(days=2),end=self.slot.end+timedelta(days=2),closed=True)
        # A day with a booking can still have free times: the calendar must prefer green.
        free=BookingSlot.objects.create(workspace=self.workspace,start=self.slot.start+timedelta(hours=2),end=self.slot.end+timedelta(hours=2))
        data=self.visitor.get(self.url+'?format=json').json()
        self.assertIn(day(self.slot.start),data['busyDates'])
        self.assertIn(day(closed.start),data['busyDates'])
        self.assertEqual([slot['id'] for slot in data['slots']],[str(free.pk)])
        self.assertEqual(data['today'],day(timezone.now()))
        self.assertEqual(data['lastDate'],day(timezone.now()+timedelta(days=180)))
        self.assertNotIn(booked.name,json.dumps(data,ensure_ascii=False))
        self.assertNotIn(booked.phone,json.dumps(data,ensure_ascii=False))
        cancel(booked)
        data=self.visitor.get(self.url+'?format=json').json()
        self.assertNotIn(day(self.slot.start),data['busyDates'])
        self.config.enabled=False;self.config.save()
        data=self.visitor.get(self.url+'?format=json').json()
        self.assertEqual(data['busyDates'],[]);self.assertEqual(data['slots'],[])

    def test_availability_uses_one_schedule_query(self):
        from workspaces.booking_views import availability_data
        self.reserve()
        BookingSlot.objects.create(workspace=self.workspace,start=self.slot.start+timedelta(days=2),end=self.slot.end+timedelta(days=2),closed=True)
        with self.assertNumQueries(1):
            data=json.loads(availability_data(self.workspace,self.config).content)
        self.assertEqual(data['slots'],[])
        self.assertEqual(len(data['busyDates']),2)

    def test_published_block_access_subscription_and_toggle(self):
        self.assertContains(self.visitor.get('/c/'+self.card.public_id),'data-booking-open')
        self.config.enabled=False;self.config.save()
        self.assertEqual(self.visitor.get(self.url+'?format=json').json()['enabled'],False)
        self.assertEqual(self.post(self.body()).status_code,422)
        self.config.enabled=True;self.config.save()
        self.sub.paid_until=timezone.now()-timedelta(days=1);self.sub.save()
        self.assertEqual(self.visitor.get(self.url).status_code,404)

    def test_draft_changes_do_not_change_live_booking_until_published(self):
        self.card.refresh_from_db();draft={**self.card.draft,'bookingEnabled':False}
        save_card(self.owner,self.card.pk,self.card.draft_version,draft)
        self.assertEqual(self.visitor.get(self.url).status_code,200)
        self.card.refresh_from_db();publish_card(self.owner,self.card.pk,self.card.draft_version)
        self.assertEqual(self.visitor.get(self.url).status_code,404)

    def test_cancel_reopens_slot_keeps_history_and_cancels_pending_push(self):
        item=self.reserve();token=item.token
        self.assertEqual(self.visitor.get('/booking/'+token).status_code,200)
        cancel(item,notify=True)
        self.assertEqual(Appointment.objects.get(pk=item.pk).status,'canceled')
        self.assertTrue(available_slots(self.workspace,self.config).filter(pk=self.slot.pk).exists())
        self.assertEqual(PushDelivery.objects.get(event_key='booking:'+str(item.pk)).status,'canceled')
        self.assertEqual(PushDelivery.objects.filter(event_key='cancel:'+str(item.pk)).count(),1)
        cancel(item,notify=True);self.assertEqual(PushDelivery.objects.filter(event_key='cancel:'+str(item.pk)).count(),1)
        second=self.reserve();self.assertNotEqual(second.token,token)
        cancel(item);self.assertEqual(Appointment.objects.get(pk=second.pk).status,'confirmed')

    def test_manage_requires_secret_token_and_explicit_post_for_cancel(self):
        item=self.reserve();url='/booking/'+item.token
        self.assertEqual(self.visitor.get('/booking/'+str(item.pk)).status_code,404)
        response=self.visitor.get(url);self.assertContains(response,'Вы записаны');self.assertEqual(response['Referrer-Policy'],'same-origin')
        item.refresh_from_db();self.assertEqual(item.status,'confirmed')
        self.assertEqual(self.visitor.post(url).status_code,403)
        self.assertEqual(self.visitor.post(url,HTTP_X_CSRFTOKEN=self.visitor.cookies['csrftoken'].value).status_code,302)
        self.assertContains(self.visitor.get(url),'Запись отменена')

    def test_calendar_utc_folding_and_alarm(self):
        item=self.reserve();self.slot.label='Очень длинное название услуги '+('я'*70);self.slot.save()
        response=self.visitor.get('/booking/'+item.token+'/calendar.ics')
        self.assertEqual(response.status_code,200)
        raw=response.content.decode();self.assertIn('BEGIN:VALARM',raw);self.assertIn('Z\r\nDTEND:',raw)
        self.assertTrue(all(len(line.encode())<=75 for line in raw.split('\r\n')))
        self.assertNotIn(item.phone,raw)

    def test_availability_shared_across_cards_and_owner_isolation(self):
        other_card=create_card(self.owner);other_card.draft['bookingEnabled']=True;other_card.save()
        publish_card(self.owner,other_card.pk,other_card.draft_version)
        self.reserve()
        self.assertEqual(self.visitor.get('/c/'+other_card.public_id+'/booking?format=json').json()['slots'],[])
        other=User.objects.create_user('other-master@example.test','password');other_workspace=Workspace.objects.create(owner=other)
        Membership.objects.create(user=other,workspace=other_workspace)
        other_client=Client();other_client.force_login(other)
        self.assertNotContains(other_client.get('/app/bookings'),'Анна')
        response=other_client.post('/app/bookings',{'operation':'close','id':str(self.slot.pk)})
        self.assertEqual(response.status_code,404)
        self.assertEqual(other_client.get(f'/app/cards/{self.card.pk}/booking-preview').status_code,404)

    def test_owner_page_forms_manual_booking_close_cancel_and_complete(self):
        self.assertContains(self.client.get('/app/bookings'),'Добавить свободные окошки')
        self.client.post('/app/bookings',{'operation':'close','id':str(self.slot.pk)})
        self.assertFalse(available_slots(self.workspace,self.config).exists())
        self.client.post('/app/bookings',{'operation':'reopen','id':str(self.slot.pk)})
        body={'operation':'manual','id':str(self.slot.pk),'name':'Анна','phone':'+79991234567','request_id':str(uuid.uuid4())}
        self.assertEqual(self.client.post('/app/bookings',body).status_code,302)
        item=Appointment.objects.get();self.assertContains(self.client.get('/app/bookings?date='+timezone.localtime(self.slot.start).date().isoformat()),'Анна')
        self.client.post('/app/bookings',{'operation':'complete','id':str(item.pk)})
        item.refresh_from_db();self.assertEqual(item.status,'confirmed')
        self.client.post('/app/bookings',{'operation':'cancel','id':str(item.pk)})
        self.slot.refresh_from_db();self.assertTrue(self.slot.closed)

    def test_batch_slots_timezone_breaks_overlap_skip_and_bounds(self):
        self.config.timezone='Asia/Vladivostok';self.config.save()
        day=timezone.localtime(timezone.now(),ZoneInfo(self.config.timezone)).date()+timedelta(days=2)
        data={'date_from':day.isoformat(),'date_to':day.isoformat(),'time_from':'10:00','time_to':'13:00','duration':'60','pause':'15','label':'Консультация'}
        self.assertEqual(create_slots(self.workspace,data),(2,0));self.assertEqual(create_slots(self.workspace,data),(0,2))
        slot=BookingSlot.objects.filter(label='Консультация').first()
        self.assertEqual(timezone.localtime(slot.start,ZoneInfo(self.config.timezone)).strftime('%H:%M'),'10:00')
        for extra in [{'duration':'0'},{'time_to':'09:00'},{'date_to':(day+timedelta(days=64)).isoformat()},{'weekdays':[]}]:
            with self.assertRaises(ValidationError):create_slots(self.workspace,{**data,**extra})

    def test_500_slots_are_created_in_bounded_batches_without_rewriting_closed_intervals(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        day=timezone.localtime(timezone.now(),ZoneInfo(self.config.timezone)).date()+timedelta(days=3)
        data={'date_from':day.isoformat(),'date_to':(day+timedelta(days=4)).isoformat(),
              'time_from':'08:00','time_to':'16:20','duration':'5','label':'Массовое расписание'}
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(create_slots(self.workspace,data),(500,0))
        self.assertLess(len(queries),15)
        self.assertLessEqual(sum('INSERT INTO' in q['sql'] for q in queries),4)
        slot=BookingSlot.objects.filter(label=data['label']).first();slot.closed=True;slot.save()
        self.assertEqual(create_slots(self.workspace,data),(0,500))
        slot.refresh_from_db();self.assertTrue(slot.closed)

    def test_notice_period_and_closed_slots(self):
        self.config.notice_minutes=1440;self.config.save()
        self.slot.start=timezone.now()+timedelta(hours=1);self.slot.end=self.slot.start+timedelta(hours=1);self.slot.save()
        self.assertEqual(self.post(self.body()).status_code,409)
        # A master can still record a phone booking inside the notice period.
        self.reserve(public=False)

    def test_reminders_once_and_only_when_due_and_respect_preferences(self):
        self.slot.start=timezone.now()+timedelta(minutes=30);self.slot.end=self.slot.start+timedelta(hours=1);self.slot.save()
        item=self.reserve();self.assertEqual(queue_reminders(),1);self.assertEqual(queue_reminders(),0)
        self.assertEqual(PushDelivery.objects.filter(kind='reminder').count(),1)
        cancel(item);self.assertEqual(PushDelivery.objects.get(kind='reminder').status,'canceled')
        item=self.reserve();Workspace.objects.filter(pk=self.workspace.pk).update(push_reminder=False)
        self.assertEqual(queue_reminders(),0)
        Workspace.objects.filter(pk=self.workspace.pk).update(push_reminder=True)
        self.slot.start=timezone.now()+timedelta(hours=2);self.slot.end=self.slot.start+timedelta(hours=1);self.slot.save()
        self.assertEqual(queue_reminders(),0)

    def test_database_guards_duplicate_booking_and_end_before_start(self):
        self.reserve()
        with self.assertRaises(IntegrityError),transaction.atomic():
            Appointment.objects.create(workspace=self.workspace,slot=self.slot,name='Другой',phone='+79991234567')
        with self.assertRaises(IntegrityError),transaction.atomic():
            BookingSlot.objects.create(workspace=self.workspace,start=timezone.now(),end=timezone.now()-timedelta(hours=1))

    def test_editor_save_roundtrip_heading_order_and_remove(self):
        self.card.refresh_from_db();form=CardForm.for_card(self.card)
        data={name:form[name].value() for name in form.fields};data['booking_enabled']='True'
        data['layout_data']=json.dumps({'order':['identity','booking','contacts']});data['block_titles']=json.dumps({'booking':'Записаться ко мне'})
        bound=CardForm.for_card(self.card,data=data);self.assertTrue(bound.is_valid(),bound.errors)
        self.assertTrue(bound.content['bookingEnabled']);self.assertIn('booking',bound.content['layout']['order'])
        data['booking_enabled']='';bound=CardForm.for_card(self.card,data=data);self.assertTrue(bound.is_valid(),bound.errors);self.assertFalse(bound.content['bookingEnabled'])
        response=self.client.get(f'/app/cards/{self.card.pk}/edit');self.assertContains(response,'data-layout-block="booking"')
        self.assertContains(response,f'/app/cards/{self.card.pk}/booking-preview')
        self.assertEqual(self.client.get(f'/app/cards/{self.card.pk}/booking-preview?format=json').json()['preview'],True)

    def test_preferences_support_booking_and_reminders(self):
        self.client.get('/app/push');body={'version':1,'preferences':{'booking':True,'reminder':True}}
        response=self.post(body,self.client,'/app/push/preferences');self.assertEqual(response.status_code,200)
        config=self.client.get('/app/push/config').json();self.assertTrue(config['preferences']['booking']);self.assertTrue(config['preferences']['reminder'])

    def test_expired_notification_and_transaction_rollback(self):
        with patch('workspaces.booking.enqueue',side_effect=RuntimeError('outbox unavailable')):
            with self.assertRaises(RuntimeError): self.reserve()
        self.assertFalse(Appointment.objects.exists())
        self.slot.start=timezone.now()+timedelta(minutes=30);self.slot.end=self.slot.start+timedelta(hours=1);self.slot.save()
        self.reserve();queue_reminders()
        self.slot.start=timezone.now()-timedelta(minutes=1);self.slot.save()
        with patch('workspaces.push.key_file') as key, patch('pywebpush.webpush') as transport:
            key.return_value.is_file.return_value=True
            self.assertEqual(send_pending(),(0,0));transport.assert_not_called()
        self.assertFalse(PushDelivery.objects.filter(status='pending').exists())

    def test_designed_card_keeps_booking_outside_fixed_design_blocks(self):
        from copy import deepcopy
        from cards.designs import DEFAULT
        self.card.refresh_from_db()
        content={**self.card.draft,'design':deepcopy(DEFAULT),'blockTitles':{'booking':'Моя запись'}}
        save_card(self.owner,self.card.pk,self.card.draft_version,content)
        self.card.refresh_from_db();publish_card(self.owner,self.card.pk,self.card.draft_version)
        self.assertContains(self.visitor.get('/c/'+self.card.public_id),'Моя запись')
        self.assertContains(self.client.get(f'/app/cards/{self.card.pk}/edit'),'data-layout-block="booking"')

    def test_reminder_waits_for_a_connected_device(self):
        self.slot.start=timezone.now()+timedelta(minutes=30);self.slot.end=self.slot.start+timedelta(hours=1);self.slot.save()
        self.reserve();self.device.active=False;self.device.save()
        self.assertEqual(queue_reminders(),0)
        self.assertFalse(Appointment.objects.get().reminder_queued_at)
        self.device.active=True;self.device.save();self.assertEqual(queue_reminders(),1)

    @override_settings(CUSTOM_DOMAINS_ENABLED=True)
    def test_customer_domain_routes_and_account_boundary(self):
        from domains.models import DomainBinding
        DomainBinding.objects.create(workspace=self.workspace,root_card=self.card,hostname='booking.example.com',
            state='active',verified_at=timezone.now(),certificate_expires_at=timezone.now()+timedelta(days=30))
        browser=Client();host={'HTTP_HOST':'booking.example.com'}
        self.assertContains(browser.get(self.url,**host),'Запись к')
        self.assertEqual(browser.get(self.url+'?format=json',**host).status_code,200)
        own=self.reserve()
        self.assertEqual(browser.get('/booking/'+own.token,**host).status_code,200)
        other_user=User.objects.create_user('domain-other@example.test','password')
        other=Workspace.objects.create(owner=other_user)
        other_slot=BookingSlot.objects.create(workspace=other,start=self.slot.start,end=self.slot.end)
        foreign=reserve(other,other_slot.pk,'Другой','+79991234567','',uuid.uuid4(),public=False)
        self.assertEqual(browser.get('/booking/'+foreign.token,**host).status_code,404)
        self.assertEqual(browser.get('/booking/'+foreign.token+'/calendar.ics',**host).status_code,404)

    def test_public_attempt_limit_uses_per_client_ip(self):
        for _ in range(30):
            self.assertEqual(self.post(self.body(slot=str(uuid.uuid4()))).status_code,409)
        self.assertEqual(self.post(self.body()).status_code,429)
        self.assertFalse(Appointment.objects.exists())

    def test_week_overview_counts_booked_free_closed_in_account_timezone(self):
        self.config.timezone='Asia/Vladivostok';self.config.save()
        zone=ZoneInfo(self.config.timezone);day=timezone.localtime(timezone.now(),zone).date()+timedelta(days=14)
        start=datetime.combine(day,datetime.min.time(),zone)+timedelta(hours=10)
        free=BookingSlot.objects.create(workspace=self.workspace,start=start,end=start+timedelta(hours=1))
        busy=BookingSlot.objects.create(workspace=self.workspace,start=start+timedelta(hours=2),end=start+timedelta(hours=3))
        BookingSlot.objects.create(workspace=self.workspace,start=start+timedelta(hours=4),end=start+timedelta(hours=5),closed=True)
        reserve(self.workspace,busy.pk,'Клиент','+79991234567','',uuid.uuid4(),public=False)
        response=self.client.get('/app/bookings?date='+day.isoformat());self.assertEqual(response.status_code,200)
        summary=next(item for item in response.context['week'] if item['date']==day)
        self.assertEqual((summary['free'],summary['booked'],summary['closed'],summary['total']),(1,1,1,3))
        self.assertEqual(len(response.context['week']),7);self.assertContains(response,'Обзор недели')

    def test_weekly_pattern_can_be_reused_without_reopening_or_overwriting_slots(self):
        day=timezone.localtime(timezone.now(),ZoneInfo(self.config.timezone)).date()+timedelta(days=2)
        body={'operation':'slots','date_from':day.isoformat(),'date_to':day.isoformat(),'time_from':'10:00','time_to':'12:00','duration':'60','pause':'0','weekdays':[str(day.weekday())],'label':'По расписанию','remember_pattern':'on'}
        self.assertEqual(self.client.post('/app/bookings',body).status_code,302)
        self.config.refresh_from_db();self.assertEqual(self.config.weekly_pattern['weekdays'],[day.weekday()])
        self.assertEqual(self.config.weekly_pattern['duration'],60)
        closed=BookingSlot.objects.filter(label='По расписанию').first();closed.closed=True;closed.save()
        item=reserve(self.workspace,BookingSlot.objects.filter(label='По расписанию',closed=False).get().pk,'Анна','+79991234567','',uuid.uuid4(),public=False)
        self.client.post('/app/bookings',{'operation':'repeat'});self.assertEqual(BookingSlot.objects.filter(label='По расписанию').count(),8)
        self.client.post('/app/bookings',{'operation':'repeat'});self.assertEqual(BookingSlot.objects.filter(label='По расписанию').count(),8)
        closed.refresh_from_db();item.refresh_from_db();self.assertTrue(closed.closed);self.assertEqual(item.status,'confirmed')
        self.assertContains(self.client.get('/app/bookings'),'Заполнить ближайшие 4 недели')

    def test_invalid_pattern_rolls_back_slots_and_saved_template(self):
        day=timezone.localdate()+timedelta(days=2)
        data={'date_from':day.isoformat(),'time_from':'09:00','time_to':'12:00','duration':60,'weekdays':[7]}
        with self.assertRaises(ValidationError):create_slots(self.workspace,data,remember=True)
        self.config.refresh_from_db();self.assertEqual(self.config.weekly_pattern,{})
        self.assertEqual(BookingSlot.objects.count(),1)

    def test_reschedule_releases_old_slot_and_preserves_receipt_with_new_calendar(self):
        item=self.reserve();token=item.token;old_slot=item.slot_id
        target=BookingSlot.objects.create(workspace=self.workspace,start=self.slot.start+timedelta(days=1),end=self.slot.end+timedelta(days=1))
        result=self.client.post('/app/bookings',{'operation':'reschedule','appointment':f'{item.pk}:1','slot':str(target.pk)})
        self.assertEqual(result.status_code,302);item.refresh_from_db()
        self.assertEqual(item.slot_id,target.pk);self.assertEqual(item.token,token);self.assertEqual(item.schedule_version,2)
        self.assertTrue(available_slots(self.workspace,self.config).filter(pk=old_slot).exists())
        self.assertFalse(available_slots(self.workspace,self.config).filter(pk=target.pk).exists())
        self.assertContains(self.visitor.get('/booking/'+token),target.start.astimezone(ZoneInfo(self.config.timezone)).strftime('%H:%M'))
        calendar=self.visitor.get('/booking/'+token+'/calendar.ics').content.decode()
        self.assertIn('SEQUENCE:1',calendar);self.assertIn(target.start.astimezone(ZoneInfo('UTC')).strftime('%Y%m%dT%H%M%SZ'),calendar)
        reschedule(item,target.pk,1);self.assertEqual(PushDelivery.objects.filter(event_key__startswith='reschedule:').count(),1)

    def test_reschedule_invalid_occupied_closed_foreign_and_stale_targets_preserve_booking(self):
        item=self.reserve();other=Workspace.objects.create(owner=User.objects.create_user('foreign-slot@example.test','password'))
        targets=[]
        for index in range(3):
            targets.append(BookingSlot.objects.create(workspace=other if index==2 else self.workspace,start=self.slot.start+timedelta(hours=(index+1)*2),end=self.slot.end+timedelta(hours=(index+1)*2),closed=index==1))
        reserve(self.workspace,targets[0].pk,'Другой','+79990001122','',uuid.uuid4(),public=False)
        for target in targets:
            with self.assertRaises(Conflict):reschedule(item,target.pk,1)
        with self.assertRaises(ValidationError):reschedule(item,'invalid',1)
        free=BookingSlot.objects.create(workspace=self.workspace,start=self.slot.start+timedelta(days=2),end=self.slot.end+timedelta(days=2))
        with self.assertRaises(Conflict):reschedule(item,free.pk,0)
        item.refresh_from_db();self.assertEqual(item.slot_id,self.slot.pk);self.assertEqual(item.schedule_version,1)
        self.assertEqual(PushDelivery.objects.get(event_key='booking:'+str(item.pk)).status,'pending')

    def test_reschedule_resets_reminders_even_when_moved_back_to_original_time(self):
        self.slot.start=timezone.now()+timedelta(minutes=30);self.slot.end=self.slot.start+timedelta(hours=1);self.slot.save()
        item=self.reserve();self.assertEqual(queue_reminders(),1)
        target=BookingSlot.objects.create(workspace=self.workspace,start=timezone.now()+timedelta(hours=3),end=timezone.now()+timedelta(hours=4))
        item=reschedule(item,target.pk,1);self.assertIsNone(item.reminder_queued_at);self.assertEqual(queue_reminders(),0)
        self.assertEqual(PushDelivery.objects.get(event_key='reminder:'+str(item.pk)).status,'canceled')
        with patch('workspaces.booking.timezone.now',return_value=target.start-timedelta(minutes=30)):
            self.assertEqual(queue_reminders(),1)
        item=reschedule(item,self.slot.pk,2);self.assertEqual(queue_reminders(),1);self.assertEqual(queue_reminders(),0)
        self.assertEqual(PushDelivery.objects.get(event_key=f'reminder:{item.pk}:2').status,'canceled')
        self.assertEqual(PushDelivery.objects.get(event_key=f'reminder:{item.pk}:3').status,'pending')
        payload=PushDelivery.objects.get(event_key=f'reschedule:{item.pk}:3').payload
        self.assertNotIn(item.phone,json.dumps(payload));self.assertNotIn(item.name,json.dumps(payload,ensure_ascii=False))
        cancel(item);self.assertFalse(PushDelivery.objects.filter(status='pending').exists())

    def test_reschedule_is_account_scoped_and_atomic_with_notifications(self):
        item=self.reserve();target=BookingSlot.objects.create(workspace=self.workspace,start=self.slot.start+timedelta(days=1),end=self.slot.end+timedelta(days=1))
        other=User.objects.create_user('move-other@example.test','password');other_workspace=Workspace.objects.create(owner=other);Membership.objects.create(user=other,workspace=other_workspace)
        client=Client();client.force_login(other)
        self.assertEqual(client.post('/app/bookings',{'operation':'reschedule','appointment':f'{item.pk}:1','slot':str(target.pk)}).status_code,404)
        with patch('workspaces.booking.enqueue',side_effect=RuntimeError('outbox unavailable')):
            with self.assertRaises(RuntimeError):reschedule(item,target.pk,1)
        item.refresh_from_db();self.assertEqual(item.slot_id,self.slot.pk);self.assertEqual(item.schedule_version,1)
        self.assertEqual(PushDelivery.objects.get(event_key='booking:'+str(item.pk)).status,'pending')

@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
@skipUnlessDBFeature('has_select_for_update')
class BookingMoveConcurrencyTests(TransactionTestCase):
    def test_two_clients_cannot_be_moved_to_the_same_slot(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections
        owner=User.objects.create_user('move-race@example.test','password');workspace=Workspace.objects.create(owner=owner)
        BookingSettings.objects.create(workspace=workspace)
        start=timezone.now()+timedelta(days=2)
        slots=[BookingSlot.objects.create(workspace=workspace,start=start+timedelta(hours=i*2),end=start+timedelta(hours=i*2+1)) for i in range(3)]
        items=[reserve(workspace,slot.pk,'Клиент','+79991234567','',uuid.uuid4(),public=False) for slot in slots[:2]]
        barrier=Barrier(2)
        def move(item):
            try:
                barrier.wait(timeout=10)
                try:reschedule(item,slots[2].pk,1);return 'moved'
                except Conflict:return 'busy'
            finally:connections['default'].close()
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(move,item) for item in items];results=[future.result(timeout=15) for future in futures]
        self.assertCountEqual(results,['moved','busy'])
        self.assertEqual(Appointment.objects.filter(slot=slots[2],status='confirmed').count(),1)
        self.assertEqual(Appointment.objects.filter(status='confirmed').count(),2)
