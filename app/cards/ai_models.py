"""Account assistant and knowledge referencing the existing account chat."""
import uuid
from django.db import models


def assistant_defaults():
    return {
        'enabled': False, 'mode': 'off', 'name': 'Помощник', 'business': '',
        'role': 'Консультант', 'objective': 'Помочь посетителю выбрать следующий шаг.',
        'goal': 'consultation', 'custom_goal': '',
        'language': 'Русский', 'address': 'вы', 'style': 'Доброжелательный и краткий',
        'max_length': 600, 'welcome': 'Здравствуйте! Чем могу помочь?',
        'no_answer': 'Уточню у владельца. Он ответит в этом чате.',
        'unavailable': 'Помощник временно недоступен. Вопрос передан владельцу.',
    }


class CardAssistant(models.Model):
    # Retained only as migration provenance. Runtime settings live on AccountAssistant.
    card = models.OneToOneField('cards.Card', on_delete=models.CASCADE, related_name='assistant')
    config = models.JSONField(default=assistant_defaults)
    version = models.PositiveIntegerField(default=1)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'ИИ-ассистент'
        verbose_name_plural = 'ИИ-ассистенты'


class AccountAssistant(models.Model):
    workspace = models.OneToOneField('workspaces.Workspace', on_delete=models.CASCADE, related_name='ai_assistant')
    config = models.JSONField(default=assistant_defaults)
    version = models.PositiveIntegerField(default=1)
    legacy_configs = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'ИИ-ассистент чата аккаунта'
        verbose_name_plural = 'ИИ-ассистенты чатов аккаунтов'


class CardAIGoals(models.Model):
    """Per-card goals; account assistant and knowledge remain shared."""
    card = models.OneToOneField('cards.Card', on_delete=models.CASCADE, related_name='ai_goals')
    config = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)


class AIKnowledge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey('workspaces.Workspace', on_delete=models.CASCADE, related_name='ai_knowledge')
    card = models.ForeignKey('cards.Card', on_delete=models.SET_NULL, null=True, blank=True, related_name='ai_knowledge')
    kind = models.CharField(max_length=12, choices=[('faq', 'Вопрос и ответ'), ('company', 'Компания'), ('service', 'Услуга')])
    title = models.CharField(max_length=200)
    content = models.TextField()
    enabled = models.BooleanField(default=True)
    version = models.PositiveIntegerField(default=1)
    embedding = models.JSONField(default=list, blank=True)
    embedding_model = models.CharField(max_length=200, blank=True)
    indexed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['title', 'id']
        verbose_name = 'знание ассистента'
        verbose_name_plural = 'База знаний ИИ'


class AIJob(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.OneToOneField('cards.CardChatMessage', on_delete=models.CASCADE, related_name='ai_job')
    workspace = models.ForeignKey('workspaces.Workspace', on_delete=models.CASCADE, related_name='ai_jobs')
    card = models.ForeignKey('cards.Card', on_delete=models.SET_NULL, null=True, blank=True)
    config_version = models.PositiveIntegerField()
    status = models.CharField(max_length=12, default='pending', choices=[
        ('pending', 'В очереди'), ('running', 'Генерация'), ('suggested', 'Подсказка владельцу'),
        ('done', 'Готово'), ('cancelled', 'Отменено')])
    answer = models.TextField(blank=True)
    source = models.CharField(max_length=16, blank=True)
    lease_until = models.DateTimeField(null=True, blank=True)
    lease_token = models.UUIDField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=['status', 'created_at'], name='ai_job_pending_idx')]


class AIRequestControl(models.Model):
    """Singleton row serializes short semaphore acquisitions across processes."""
    id = models.PositiveSmallIntegerField(primary_key=True, default=1)


class AIRequestLease(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    expires_at = models.DateTimeField(db_index=True)
