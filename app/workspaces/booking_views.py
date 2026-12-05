import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from django.contrib import messages
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse, Http404, HttpResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from cards.card_features import ZONES, DAYS
from cards.chat_views import api, payload
from cards.services import workspace_for, public_card, own_card, Conflict
from .models import Workspace, BookingSlot, BookingSettings, Appointment
from .booking import settings_for, create_slots, reserve, cancel, cancel_deliveries, reschedule


@login_required
@never_cache
@require_http_methods(['GET','POST'])
def index(request):
    workspace=workspace_for(request.user); config=settings_for(workspace)
    if request.method=='POST':
        try:
            operation=request.POST.get('operation')
            if operation=='slots':
                created,skipped=create_slots(workspace,request.POST,remember=request.POST.get('remember_pattern')=='on')
                messages.success(request,f'Добавлено окошек: {created}. Пропущено пересечений: {skipped}.')
            elif operation=='repeat':
                with transaction.atomic():
                    Workspace.objects.select_for_update().get(pk=workspace.pk)
                    pattern=settings_for(workspace).weekly_pattern
                    if not pattern: raise ValidationError('Сначала добавьте окошки с галочкой «Запомнить недельное расписание».')
                    first=timezone.localtime(timezone.now(),ZoneInfo(config.timezone)).date()
                    created,skipped=create_slots(workspace,{**pattern,'date_from':first.isoformat(),'date_to':(first+timedelta(days=27)).isoformat()})
                messages.success(request,f'Расписание на 4 недели: добавлено {created}, существующих окошек пропущено {skipped}.')
            elif operation=='reschedule':
                appointment_id,version=request.POST.get('appointment','').rsplit(':',1)
                item=get_object_or_404(Appointment,workspace=workspace,pk=appointment_id)
                moved=reschedule(item,request.POST.get('slot'),version)
                messages.success(request,'Запись перенесена. Прежнее окошко снова свободно. Согласуйте новое время с клиентом.')
                return redirect(reverse('bookings')+'?date='+timezone.localtime(moved.slot.start,ZoneInfo(config.timezone)).date().isoformat())
            elif operation=='settings':
                zone=request.POST.get('timezone')
                if zone not in dict(ZONES): raise ValidationError('Выберите часовой пояс.')
                reminder=int(request.POST.get('reminder_minutes','60')); notice=int(request.POST.get('notice_minutes','60'))
                location=request.POST.get('location','').strip()
                if reminder not in (15,30,60,120,1440) or notice not in (0,30,60,120,1440) or len(location)>300: raise ValidationError('Проверьте настройки записи.')
                with transaction.atomic():
                    Workspace.objects.select_for_update().get(pk=workspace.pk)
                    config=settings_for(workspace)
                    config.enabled=request.POST.get('enabled')=='on'; config.timezone=zone
                    config.reminder_minutes=reminder; config.notice_minutes=notice; config.location=location; config.save()
                messages.success(request,'Настройки записи сохранены.')
            elif operation in ('close','reopen','cancel','complete','manual'):
                with transaction.atomic():
                    Workspace.objects.select_for_update().get(pk=workspace.pk)
                    if operation in ('close','reopen'):
                        slot=get_object_or_404(BookingSlot,workspace=workspace,pk=request.POST.get('id'))
                        if slot.appointments.filter(status='confirmed').exists(): raise Conflict('Сначала отмените запись клиента.')
                        slot.closed=operation=='close'; slot.save(update_fields=['closed'])
                    elif operation=='manual':
                        reserve(workspace,request.POST.get('id'),request.POST.get('name',''),request.POST.get('phone',''),request.POST.get('comment',''),request.POST.get('request_id'),public=False)
                    else:
                        item=get_object_or_404(Appointment,workspace=workspace,pk=request.POST.get('id'))
                        if operation=='cancel': cancel(item,reopen=request.POST.get('reopen')=='on')
                        elif item.status=='confirmed':
                            if item.slot.end>timezone.now(): raise ValidationError('Завершить приём можно после его окончания.')
                            item.status='completed'; item.save(update_fields=['status']); cancel_deliveries(item)
                            BookingSlot.objects.filter(pk=item.slot_id).update(closed=True)
                messages.success(request,'Расписание обновлено.')
            else: raise ValidationError('Неизвестное действие.')
        except (ValidationError,Conflict,ValueError,TypeError) as error:
            messages.error(request,' '.join(error.messages) if isinstance(error,ValidationError) else str(error) if isinstance(error,Conflict) else 'Проверьте данные формы.')
        return redirect(reverse('bookings')+'?date='+request.POST.get('selected_date',timezone.localdate().isoformat()))
    zone=ZoneInfo(config.timezone); today=timezone.localtime(timezone.now(),zone).date()
    try: selected=datetime.strptime(request.GET.get('date',''),'%Y-%m-%d').date()
    except ValueError: selected=today
    if abs((selected-today).days)>3660: selected=today
    start=datetime.combine(selected,datetime.min.time(),zone); end=start+timedelta(days=1)
    slots=list(BookingSlot.objects.filter(workspace=workspace,start__gte=start,start__lt=end).prefetch_related('appointments'))
    for slot in slots:
        slot.active_booking=next((item for item in slot.appointments.all() if item.status=='confirmed'),None)
        slot.past=slot.end<=timezone.now()
        slot.future=slot.start>timezone.now()
        slot.request_id=uuid.uuid4()
    now=timezone.now()
    upcoming=list(Appointment.objects.filter(workspace=workspace,status='confirmed',slot__end__gt=now).select_related('slot').order_by('slot__start')[:500])
    transfer_slots=BookingSlot.objects.filter(workspace=workspace,closed=False,start__gt=now).exclude(appointments__status='confirmed')[:500]
    monday=selected-timedelta(days=selected.weekday());week_start=datetime.combine(monday,datetime.min.time(),zone)
    week=[{'date':monday+timedelta(days=i),'label':DAYS[i],'free':0,'booked':0,'closed':0,'total':0} for i in range(7)]
    from django.db.models import Exists, OuterRef
    confirmed=Appointment.objects.filter(slot_id=OuterRef('pk'),status='confirmed')
    for when,closed,booked in BookingSlot.objects.filter(workspace=workspace,start__gte=week_start,start__lt=week_start+timedelta(days=7)).annotate(booked=Exists(confirmed)).values_list('start','closed','booked'):
        day=week[(timezone.localtime(when,zone).date()-monday).days];day['total']+=1
        if booked: day['booked']+=1
        elif closed: day['closed']+=1
        elif when>now: day['free']+=1
    canceled=Appointment.objects.filter(workspace=workspace,slot__start__gte=start,slot__start__lt=end).exclude(status='confirmed').select_related('slot').order_by('slot__start')
    return render(request,'bookings/index.html',{'config':config,'zone':config.timezone,'zones':ZONES,'days':list(enumerate(DAYS)),
        'slots':slots,'upcoming':upcoming[:20],'history':canceled,'selected':selected,'today':today,
        'transfer_appointments':[item for item in upcoming if item.slot.start>now],'transfer_slots':transfer_slots,
        'week':week,'week_previous':selected-timedelta(days=7),'week_next':selected+timedelta(days=7),
        'pattern':config.weekly_pattern or {'time_from':'09:00','time_to':'18:00','duration':60,'pause':0,'weekdays':list(range(7)),'label':'Приём'},
        'previous':selected-timedelta(days=1),'next':selected+timedelta(days=1),
        'reminders':[(15,'За 15 минут'),(30,'За 30 минут'),(60,'За час'),(120,'За 2 часа'),(1440,'За сутки')],
        'notices':[(0,'В любое время до начала'),(30,'За 30 минут'),(60,'За час'),(120,'За 2 часа'),(1440,'За сутки')]})


def public_available(request, public_id):
    card=public_card(public_id,workspace=getattr(request,'domain_workspace',None))
    if not card.published_revision.content.get('bookingEnabled'): raise Http404
    return card


@never_cache
@ensure_csrf_cookie
@require_http_methods(['GET','POST'])
@api
def public(request, public_id):
    card=public_available(request,public_id); config=settings_for(card.workspace)
    if request.method=='POST':
        body=payload(request)
        if body.get('consent') is not True: raise ValidationError('Подтвердите передачу контактных данных мастеру для записи.')
        identity=salted_hmac('booking-rate',request.META.get('HTTP_X_REAL_IP' if settings.TRUST_PROXY else 'REMOTE_ADDR','')).hexdigest()
        key='booking-rate:'+identity
        cache.add(key,0,3600)
        try: count=cache.incr(key)
        except ValueError: count=1; cache.set(key,1,3600)
        if count>30: return JsonResponse({'error':'Слишком много попыток. Попробуйте позже.'},status=429)
        item=reserve(card.workspace,body.get('slot'),body.get('name',''),body.get('phone',''),body.get('comment',''),body.get('requestId'),card=card)
        return JsonResponse({'ok':True,'manageUrl':reverse('booking_manage',args=[item.token])})
    if request.GET.get('format')=='json':
        return availability_data(card.workspace,config)
    return render(request,'bookings/public.html',{'card':card,'booking_url':reverse('booking_public',args=[card.public_id])})


def availability_data(workspace,config,preview=False):
    from django.db.models import Exists, OuterRef
    zone=ZoneInfo(config.timezone); now=timezone.now()
    slots=[]; busy_dates=set(); earliest=now+timedelta(minutes=config.notice_minutes)
    if config.enabled:
        confirmed=Appointment.objects.filter(slot_id=OuterRef('pk'),status='confirmed')
        schedule=BookingSlot.objects.filter(workspace=workspace,start__gte=now,
            start__lte=now+timedelta(days=180)).annotate(reserved=Exists(confirmed)).values_list('pk','start','end','label','closed','reserved')
        # One bounded-range query, no appointment data or model instances to load.
        for pk,start,end,label,closed,reserved in schedule.iterator(chunk_size=1000):
            local_start=timezone.localtime(start,zone); day=local_start.date().isoformat()
            if closed or reserved:
                busy_dates.add(day)
            elif start>=earliest and len(slots)<5000:
                slots.append({'id':str(pk),'date':day,'start':local_start.strftime('%H:%M'),
                    'end':timezone.localtime(end,zone).strftime('%H:%M'),'label':label})
    return JsonResponse({'enabled':config.enabled,'timezone':config.timezone,'timezoneLabel':config.timezone_label,'location':config.location,'preview':preview,
        'today':timezone.localtime(now,zone).date().isoformat(),
        'lastDate':timezone.localtime(now+timedelta(days=180),zone).date().isoformat(),'busyDates':sorted(busy_dates),
        'privacyUrl':settings.PUBLIC_BASE_URL+'/legal/privacy',
        'slots':slots})


@login_required
@never_cache
@require_http_methods(['GET'])
def preview(request,pk):
    card=own_card(request.user,pk)
    return availability_data(card.workspace,settings_for(card.workspace),preview=True)


@never_cache
@require_http_methods(['GET','POST'])
def manage(request, token):
    item=managed_item(request,token)
    config=settings_for(item.workspace)
    if request.method=='POST':
        if item.slot.start>timezone.now(): cancel(item,notify=True)
        return redirect('booking_manage',token=token)
    response=render(request,'bookings/manage.html',{'item':item,'config':config,'zone':config.timezone,
        'future':item.slot.start>timezone.now(),'calendar_url':reverse('booking_calendar',args=[token])})
    response['Referrer-Policy']='same-origin'; response['X-Robots-Tag']='noindex, nofollow'
    return response


@never_cache
@require_http_methods(['GET'])
def calendar(request,token):
    item=managed_item(request,token)
    config=settings_for(item.workspace)
    def escape(value): return value.replace('\\','\\\\').replace('\r','').replace('\n','\\n').replace(';','\\;').replace(',','\\,')
    def stamp(value): return value.astimezone(ZoneInfo('UTC')).strftime('%Y%m%dT%H%M%SZ')
    lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Visiooo//Bookings//RU','BEGIN:VEVENT','UID:'+str(item.pk)+'@visiooo',
        'DTSTAMP:'+stamp(timezone.now()),'SEQUENCE:'+str(item.schedule_version-1),'DTSTART:'+stamp(item.slot.start),'DTEND:'+stamp(item.slot.end),
        'SUMMARY:'+escape(item.slot.label),'LOCATION:'+escape(config.location),
        'STATUS:'+('CANCELLED' if item.status=='canceled' else 'CONFIRMED'),
        'BEGIN:VALARM','TRIGGER:-PT30M','ACTION:DISPLAY','DESCRIPTION:Скоро приём','END:VALARM','END:VEVENT','END:VCALENDAR','']
    # Fold by UTF-8 bytes to comply with RFC 5545, including Cyrillic titles.
    folded=[]
    for line in lines:
        part=''
        for char in line:
            if len((part+char).encode('utf-8'))>73: folded.append(part); part=' '+char
            else: part+=char
        folded.append(part)
    response=HttpResponse('\r\n'.join(folded),content_type='text/calendar; charset=utf-8')
    response['Content-Disposition']='attachment; filename="appointment.ics"'; response['X-Robots-Tag']='noindex'
    return response


def managed_item(request,token):
    scope={'workspace':request.domain_workspace} if getattr(request,'domain_workspace',None) else {}
    if len(token)>64: raise Http404
    return get_object_or_404(Appointment.objects.select_related('slot','workspace'),token=token,**scope)
