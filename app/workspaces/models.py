import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


class Workspace(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name='Владелец')
    name = models.CharField(max_length=160, default='Мои визитки', verbose_name='Название')
    chat_enabled = models.BooleanField('Подключён чат аккаунта', default=False,
        help_text='Отдельная дополнительная опция для всех визиток аккаунта. Пока подключается администратором для тестирования.')
    chat_access_until = models.DateTimeField('Чат доступен до', null=True, blank=True,
        help_text='Пусто — тестовый доступ без срока. Позже срок может продлеваться отдельной оплатой чата.')
    push_visits = models.BooleanField('Push: посещения визиток', default=False)
    push_unique = models.BooleanField('Push: уникальные посетители', default=False)
    push_chat = models.BooleanField('Push: сообщения в чат', default=False)
    push_booking = models.BooleanField('Push: новые записи и отмены', default=False)
    push_reminder = models.BooleanField('Push: напоминания о записи', default=False)
    push_version = models.PositiveIntegerField(default=1, editable=False)

    @property
    def chat_available(self):
        return self.chat_enabled and (self.chat_access_until is None or self.chat_access_until > timezone.now())

    def __str__(self):
        return self.name

    class Meta:
        verbose_name = 'личный кабинет'
        verbose_name_plural = 'Личные кабинеты'


class Membership(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name='Пользователь')
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, verbose_name='Личный кабинет')
    role = models.CharField(max_length=10, choices=[('owner', 'Владелец')], default='owner', verbose_name='Роль')

    class Meta:
        verbose_name = 'участник кабинета'
        verbose_name_plural = 'Участники кабинетов'
        constraints = [models.UniqueConstraint(fields=['user', 'workspace'], name='unique_membership')]


from .push_models import PushDevice, PushDelivery  # noqa: E402,F401
from .booking_models import BookingSettings, BookingSlot, Appointment  # noqa: E402,F401
