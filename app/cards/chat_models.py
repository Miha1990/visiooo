"""Optional card chat. Access is granted separately from card/template content."""
import uuid
from django.db import models


def default_chatbot():
    return {'enabled': True, 'title': 'Помощник',
            'welcome': 'Здравствуйте! Напишите, что вас интересует, и я помогу найти ответ.',
            'fallback': 'Вопрос передан владельцу визитки. Ответ появится здесь — можно вернуться позже с этого устройства.',
            'rules': []}


class CardChatSettings(models.Model):
    card = models.OneToOneField('cards.Card', on_delete=models.CASCADE, related_name='chat_settings')
    config = models.JSONField(default=default_chatbot)
    version = models.PositiveIntegerField(default=1)


class CardChatThread(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    card = models.ForeignKey('cards.Card', on_delete=models.CASCADE, related_name='chat_threads')
    visitor_hash = models.CharField(max_length=64)
    visitor_name = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=8, default='BOT', choices=[
        ('BOT', 'Помощник'), ('WAITING', 'Ждут ответа'), ('ACTIVE', 'Переписка'), ('CLOSED', 'Завершён')])
    escalated = models.BooleanField(default=False)
    last_seq = models.PositiveIntegerField(default=0)
    owner_read = models.PositiveIntegerField(default=0)
    visitor_read = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['card', 'visitor_hash'], name='unique_card_chat_visitor')]
        indexes = [models.Index(fields=['card', 'status', '-updated_at'], name='chat_card_status_idx')]


class CardChatMessage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    thread = models.ForeignKey(CardChatThread, on_delete=models.CASCADE, related_name='messages')
    seq = models.PositiveIntegerField()
    role = models.CharField(max_length=8, choices=[('VISITOR', 'Посетитель'), ('BOT', 'Помощник'), ('OWNER', 'Владелец')])
    text = models.TextField()
    request_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['seq']
        constraints = [models.UniqueConstraint(fields=['thread', 'seq'], name='unique_chat_message_seq'),
                       models.UniqueConstraint(fields=['thread', 'role', 'request_id'], name='unique_chat_request')]


class CardChatImage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    card = models.ForeignKey('cards.Card', on_delete=models.CASCADE, related_name='chat_images')
    image = models.BinaryField()
    bytes = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
