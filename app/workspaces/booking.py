"""All schedule mutations lock the account, including public reservation and reminders."""
from datetime import datetime, timedelta
import re
import uuid
from zoneinfo import ZoneInfo
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import DateTimeField, DurationField, ExpressionWrapper, F, Value, IntegerField, Exists, OuterRef, Q
from django.db.models.functions import Cast
from django.utils import timezone
from cards.services import Conflict
from .models import Workspace, BookingSlot, BookingSettings, Appointment, PushDelivery, PushDevice
from .push import enqueue


def settings_for(workspace):
    return BookingSettings.objects.get_or_create(workspace=workspace)[0]


def available_slots(workspace, config):
    return BookingSlot.objects.filter(workspace=workspace, closed=False,
        start__gte=timezone.now()+timedelta(minutes=config.notice_minutes),
        start__lte=timezone.now()+timedelta(days=180)).exclude(appointments__status='confirmed')


def contact(name, phone, comment=''):
    if not all(isinstance(value,str) for value in (name,phone,comment)):
        raise ValidationError('Проверьте имя, телефон и комментарий.')
    name, phone, comment = name.strip(), phone.strip(), comment.strip()
    if not name or len(name)>100 or len(comment)>500 or len(phone)>30 or not re.fullmatch(r'\+?[\d\s()\-]+', phone) or not 7<=len(re.sub(r'\D','',phone))<=15:
        raise ValidationError('Укажите имя и телефон с кодом страны. Комментарий — до 500 символов.')
    if any(ord(c)<32 for c in name+phone) or any(ord(c)<32 and c not in '\n\r\t' for c in comment):
        raise ValidationError('Проверьте имя и телефон.')
    return name, phone, comment


def cancel_deliveries(appointment):
    key=str(appointment.pk)
    PushDelivery.objects.filter(Q(event_key='booking:'+key)|Q(event_key='reminder:'+key)|Q(event_key__startswith='reminder:'+key+':')|Q(event_key__startswith='reschedule:'+key+':'),
        workspace=appointment.workspace,status__in=['pending','sending']).update(status='canceled', finished_at=timezone.now(), lease_until=None)


@transaction.atomic
def reschedule(appointment, slot_id, expected_version):
    workspace=Workspace.objects.select_for_update().get(pk=appointment.workspace_id)
    item=Appointment.objects.select_for_update().select_related('slot').get(pk=appointment.pk,workspace=workspace)
    try:
        slot_id=uuid.UUID(str(slot_id)); expected_version=int(expected_version)
    except (ValueError,TypeError,AttributeError):
        raise ValidationError('Выберите запись и новое свободное время.')
    if item.status!='confirmed' or item.slot.start<=timezone.now():
        raise Conflict('Перенести можно только будущую действующую запись.')
    if item.slot_id==slot_id: return item
    if item.schedule_version!=expected_version:
        raise Conflict('Запись уже изменена. Обновите расписание и выберите время заново.')
    target=BookingSlot.objects.filter(workspace=workspace,pk=slot_id,closed=False,start__gt=timezone.now()).exclude(appointments__status='confirmed').first()
    if target is None:
        raise Conflict('Это время уже занято или недоступно. Выберите другое окошко.')
    cancel_deliveries(item)
    item.slot=target;item.schedule_version+=1;item.reminder_queued_at=None
    item.save(update_fields=['slot','schedule_version','reminder_queued_at'])
    config=settings_for(workspace);local=timezone.localtime(target.start,ZoneInfo(config.timezone))
    enqueue(workspace,'booking',f'reschedule:{item.pk}:{item.schedule_version}','Запись перенесена',
        'Новое время: '+local.strftime('%d.%m в %H:%M')+'.','/app/bookings?date='+local.date().isoformat(),expires_at=target.start)
    return item


def slot_pattern(data):
    try:
        opening=datetime.strptime(data['time_from'],'%H:%M').time();closing=datetime.strptime(data['time_to'],'%H:%M').time()
        duration,pause=int(data['duration']),int(data.get('pause') or 0)
        weekdays={int(day) for day in (data.getlist('weekdays') if hasattr(data,'getlist') else data.get('weekdays',range(7)))}
        label=(data.get('label') or 'Приём').strip()
    except (KeyError,ValueError,TypeError,AttributeError):
        raise ValidationError('Проверьте время, дни недели и длительность.')
    if closing<=opening or not 5<=duration<=720 or not 0<=pause<=180 or not weekdays or not weekdays<=set(range(7)) or len(label)>100:
        raise ValidationError('Выберите дни недели и длительность от 5 до 720 минут. Конец дня должен быть позже начала.')
    return {'time_from':opening.strftime('%H:%M'),'time_to':closing.strftime('%H:%M'),'duration':duration,'pause':pause,'weekdays':sorted(weekdays),'label':label}


@transaction.atomic
def reserve(workspace, slot_id, name, phone, comment, request_id, *, card=None, public=True):
    workspace = Workspace.objects.select_for_update().get(pk=workspace.pk)
    config = settings_for(workspace)
    name, phone, comment = contact(name,phone,comment)
    try:
        request_id = uuid.UUID(str(request_id)); slot_id = uuid.UUID(str(slot_id))
    except (ValueError,TypeError,AttributeError):
        raise ValidationError('Выберите свободное время.')
    previous = Appointment.objects.filter(workspace=workspace, request_id=request_id).first()
    if previous:
        if (previous.name,previous.phone,previous.comment,previous.slot_id) != (name,phone,comment,slot_id):
            raise Conflict('Запрос уже использован. Обновите страницу.')
        return previous
    if public and not config.enabled:
        raise ValidationError('Онлайн-запись временно закрыта.')
    slots = available_slots(workspace,config) if public else BookingSlot.objects.filter(workspace=workspace,closed=False,start__gt=timezone.now()).exclude(appointments__status='confirmed')
    slot = slots.filter(pk=slot_id).first()
    if slot is None:
        raise Conflict('Это время уже занято или недоступно. Выберите другое окошко.')
    appointment = Appointment.objects.create(workspace=workspace,slot=slot,card=card,
        name=name,phone=phone,comment=comment,request_id=request_id)
    start = timezone.localtime(slot.start,ZoneInfo(config.timezone)).strftime('%d.%m в %H:%M')
    enqueue(workspace,'booking','booking:'+str(appointment.pk),'Новая запись',
        f'Клиент записался на {start}.','/app/bookings?date='+timezone.localtime(slot.start,ZoneInfo(config.timezone)).date().isoformat(),expires_at=slot.start)
    return appointment


@transaction.atomic
def cancel(appointment, *, reopen=True, notify=False):
    workspace = Workspace.objects.select_for_update().get(pk=appointment.workspace_id)
    appointment = Appointment.objects.select_for_update().select_related('slot').get(pk=appointment.pk,workspace=workspace)
    if appointment.status != 'confirmed':
        return
    if notify and appointment.slot.start <= timezone.now():
        return
    appointment.status='canceled'; appointment.canceled_at=timezone.now()
    appointment.save(update_fields=['status','canceled_at'])
    BookingSlot.objects.filter(pk=appointment.slot_id).update(closed=not reopen)
    cancel_deliveries(appointment)
    if notify:
        enqueue(workspace,'booking','cancel:'+str(appointment.pk),'Запись отменена',
            'Клиент отменил запись. Окошко снова свободно.','/app/bookings')


@transaction.atomic
def create_slots(workspace, data, *, remember=False):
    Workspace.objects.select_for_update().get(pk=workspace.pk)
    config = settings_for(workspace)
    try:
        first = datetime.strptime(data['date_from'],'%Y-%m-%d').date()
        last = datetime.strptime(data.get('date_to') or data['date_from'],'%Y-%m-%d').date()
    except (KeyError,ValueError,TypeError):
        raise ValidationError('Проверьте даты, время и длительность.')
    now = timezone.now(); zone=ZoneInfo(config.timezone); today=timezone.localtime(now,zone).date()
    pattern=slot_pattern(data);opening=datetime.strptime(pattern['time_from'],'%H:%M').time();closing=datetime.strptime(pattern['time_to'],'%H:%M').time()
    duration,pause,weekdays,label=pattern['duration'],pattern['pause'],pattern['weekdays'],pattern['label']
    if first<today or last<first or last>today+timedelta(days=180) or (last-first).days>62:
        raise ValidationError('Выберите период до 63 дней в ближайшие полгода, дни недели и длительность от 5 до 720 минут. Конец дня должен быть позже начала.')
    candidates=[]; day=first
    while day<=last:
        if day.weekday() in weekdays:
            start=datetime.combine(day,opening,zone); end_day=datetime.combine(day,closing,zone)
            while start+timedelta(minutes=duration)<=end_day:
                end=start+timedelta(minutes=duration)
                if start>now: candidates.append((start,end))
                start=end+timedelta(minutes=pause)
        day+=timedelta(days=1)
    if len(candidates)>500 or not candidates:
        raise ValidationError('Нужно от 1 до 500 будущих окошек за одно добавление.')
    existing=list(BookingSlot.objects.filter(workspace=workspace,start__lt=candidates[-1][1],end__gt=candidates[0][0]).order_by('start').values_list('start','end'))
    pending=[]; skipped=0; index=0
    for start,end in candidates:
        # Closed intervals can be reopened explicitly, never overwritten by a batch.
        while index<len(existing) and existing[index][1]<=start: index+=1
        if index<len(existing) and existing[index][0]<end: skipped+=1; continue
        pending.append(BookingSlot(workspace=workspace,start=start,end=end,label=label))
    BookingSlot.objects.bulk_create(pending,batch_size=500)
    if remember:
        config.weekly_pattern=pattern;config.save(update_fields=['weekly_pattern'])
    return len(pending),skipped


def queue_reminders():
    now=timezone.now(); count=0
    # A bounded scan is safe with multiple workers: account lock and recheck are mandatory.
    interval=ExpressionWrapper(Cast(F('workspace__booking_settings__reminder_minutes'),IntegerField())*Value(timedelta(minutes=1)),output_field=DurationField())
    deadline=ExpressionWrapper(Value(now)+interval,output_field=DateTimeField())
    ids=Appointment.objects.alias(has_device=Exists(PushDevice.objects.filter(workspace_id=OuterRef('workspace_id'),active=True))).filter(has_device=True,status='confirmed',reminder_queued_at__isnull=True,
        slot__start__gt=now,slot__start__lte=deadline,
        workspace__push_reminder=True).order_by('slot__start').values_list('pk','workspace_id')[:500]
    for pk,workspace_id in list(ids):
        with transaction.atomic():
            workspace=Workspace.objects.select_for_update().get(pk=workspace_id)
            config=settings_for(workspace)
            item=Appointment.objects.select_related('slot').get(pk=pk)
            if item.status!='confirmed' or item.reminder_queued_at or not workspace.push_reminder or not now<item.slot.start<=now+timedelta(minutes=config.reminder_minutes): continue
            start=timezone.localtime(item.slot.start,ZoneInfo(config.timezone)).strftime('%H:%M')
            event_key='reminder:'+str(item.pk)+(f':{item.schedule_version}' if item.schedule_version>1 else '')
            enqueue(workspace,'reminder',event_key,'Скоро запись',
                f'Приём начинается в {start}.','/app/bookings?date='+timezone.localtime(item.slot.start,ZoneInfo(config.timezone)).date().isoformat(),expires_at=item.slot.start)
            item.reminder_queued_at=now; item.save(update_fields=['reminder_queued_at']); count+=1
    return count
