"""One master per account; availability is shared by all of their cards."""
import secrets
import uuid
from django.db import models
from django.db.models import Q, F


def booking_token():
    return secrets.token_urlsafe(32)


class BookingSettings(models.Model):
    workspace = models.OneToOneField('workspaces.Workspace', on_delete=models.CASCADE, related_name='booking_settings')
    enabled = models.BooleanField(default=False)
    timezone = models.CharField(max_length=40, default='Europe/Moscow')
    reminder_minutes = models.PositiveIntegerField(default=60)
    notice_minutes = models.PositiveIntegerField(default=60)
    location = models.CharField(max_length=300, blank=True)
    weekly_pattern = models.JSONField(default=dict, blank=True)

    @property
    def timezone_label(self):
        from cards.card_features import ZONES
        return dict(ZONES).get(self.timezone, self.timezone)


class BookingSlot(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey('workspaces.Workspace', on_delete=models.CASCADE, related_name='booking_slots')
    start = models.DateTimeField(db_index=True)
    end = models.DateTimeField()
    label = models.CharField(max_length=100, default='Приём')
    closed = models.BooleanField(default=False)

    class Meta:
        ordering = ['start', 'pk']
        constraints = [models.UniqueConstraint(fields=['workspace', 'start'], name='booking_slot_start_unique'),
                       models.CheckConstraint(condition=Q(end__gt=F('start')), name='booking_slot_positive')]


class Appointment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey('workspaces.Workspace', on_delete=models.CASCADE)
    slot = models.ForeignKey(BookingSlot, on_delete=models.RESTRICT, related_name='appointments')
    card = models.ForeignKey('cards.Card', null=True, blank=True, on_delete=models.SET_NULL)
    request_id = models.UUIDField(default=uuid.uuid4)
    token = models.CharField(max_length=64, unique=True, default=booking_token, editable=False)
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=30)
    comment = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=12, default='confirmed', choices=[('confirmed', 'Записан'), ('canceled', 'Отменён'), ('completed', 'Завершён')])
    created_at = models.DateTimeField(auto_now_add=True)
    canceled_at = models.DateTimeField(null=True, blank=True)
    reminder_queued_at = models.DateTimeField(null=True, blank=True)
    schedule_version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['slot'], condition=Q(status='confirmed'), name='booking_one_confirmed_slot'),
                       models.UniqueConstraint(fields=['workspace', 'request_id'], name='booking_request_once')]
        indexes = [models.Index(fields=['workspace', 'status'], name='booking_owner_status')]
