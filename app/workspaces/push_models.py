import uuid
from django.db import models
from django.utils import timezone


class PushDevice(models.Model):
    id = models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    workspace = models.ForeignKey('workspaces.Workspace',on_delete=models.CASCADE,related_name='push_devices')
    endpoint = models.TextField()
    endpoint_hash = models.CharField(max_length=64,unique=True)
    p256dh = models.CharField(max_length=120)
    auth = models.CharField(max_length=32)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class PushDelivery(models.Model):
    workspace = models.ForeignKey('workspaces.Workspace',on_delete=models.CASCADE)
    device = models.ForeignKey(PushDevice,on_delete=models.CASCADE,related_name='deliveries')
    kind = models.CharField(max_length=8,choices=[('visit','Посещение'),('unique','Уникальный посетитель'),('chat','Сообщение'),('test','Проверка'),('booking','Запись'),('reminder','Напоминание')])
    event_key = models.CharField(max_length=180)
    payload = models.JSONField()
    status = models.CharField(max_length=8,default='pending',choices=[('pending','Ожидает'),('sending','Отправляется'),('sent','Отправлено'),('failed','Ошибка'),('canceled','Отменено')])
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt = models.DateTimeField(default=timezone.now)
    lease_until = models.DateTimeField(null=True,blank=True)
    error = models.CharField(max_length=160,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True,blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['device','event_key'],name='push_event_per_device')]
        indexes = [models.Index(fields=['status','next_attempt'],name='push_pending_idx')]
