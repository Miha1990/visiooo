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
    protect_history = models.BooleanField(default=False)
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
    KINDS = [('faq', 'Вопрос и ответ'), ('company', 'Информация о компании'), ('author', 'Информация об авторе'),
             ('product', 'Товар'), ('service', 'Услуга'), ('plan', 'Тариф'), ('training', 'Программа обучения'),
             ('objection', 'Возражение'), ('keyword', 'Кодовое слово'), ('sales', 'Сценарий продаж'),
             ('contacts', 'Контакты'), ('restriction', 'Ограничение'), ('other', 'Другое')]
    VISIBILITY = [('public', 'Общедоступная информация'), ('direct', 'Только по прямому запросу'),
                  ('context', 'Использовать для понимания контекста'), ('owner', 'Только для владельца'),
                  ('forbidden', 'Запрещено сообщать клиентам')]
    DISCLOSURE = [('allow', 'Разрешено'), ('direct', 'Только по прямому запросу'), ('deny', 'Запрещено')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey('workspaces.Workspace', on_delete=models.CASCADE, related_name='ai_knowledge')
    card = models.ForeignKey('cards.Card', on_delete=models.SET_NULL, null=True, blank=True, related_name='ai_knowledge')
    kind = models.CharField(max_length=12, choices=KINDS)
    title = models.CharField(max_length=200)
    content = models.TextField()
    enabled = models.BooleanField(default=True)
    publish_enabled = models.BooleanField(default=True)
    category = models.CharField(max_length=100, blank=True)
    question = models.CharField(max_length=200, blank=True)
    alternatives = models.JSONField(default=list, blank=True)
    keywords = models.JSONField(default=list, blank=True)
    keyword_mode = models.CharField(max_length=8, default='exact', choices=[('exact', 'Всё сообщение'), ('phrase', 'Целая фраза в сообщении')])
    priority = models.PositiveSmallIntegerField(default=50)
    source = models.CharField(max_length=500, blank=True)
    valid_on = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, default='approved', choices=[('approved', 'Утверждено'), ('pending', 'Ожидает подтверждения'), ('rejected', 'Отклонено')])
    visibility = models.CharField(max_length=12, default='public', choices=VISIBILITY)
    link_policy = models.CharField(max_length=6, default='allow', choices=DISCLOSURE)
    contact_policy = models.CharField(max_length=6, default='allow', choices=DISCLOSURE)
    is_paid_material = models.BooleanField(default=False)
    material_policy = models.CharField(max_length=6, default='direct', choices=DISCLOSURE)
    scope_all = models.BooleanField(default=True)
    assigned_cards = models.ManyToManyField('cards.Card', blank=True, related_name='assigned_ai_knowledge')
    usage_count = models.PositiveIntegerField(default=0)
    index_error = models.CharField(max_length=300, blank=True)
    retry_index_at = models.DateTimeField(null=True, blank=True)
    duplicate_of = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='duplicates')
    training = models.ForeignKey('AIKnowledgeTraining', on_delete=models.SET_NULL, null=True, blank=True, related_name='proposals')
    evidence = models.TextField(blank=True)
    analysis = models.JSONField(default=dict, blank=True)
    version = models.PositiveIntegerField(default=1)
    embedding = models.JSONField(default=list, blank=True)
    embedding_model = models.CharField(max_length=200, blank=True)
    indexed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['title', 'id']
        verbose_name = 'знание ассистента'
        verbose_name_plural = 'База знаний ИИ'
        constraints = [models.CheckConstraint(condition=models.Q(status='approved') | models.Q(enabled=False),
                                               name='ai_knowledge_draft_disabled')]

    def save(self, *args, **kwargs):
        # Also protect older workers during rolling updates: they only check enabled.
        if self.status != 'approved':
            self.enabled = False
            if kwargs.get('update_fields') is not None:
                kwargs['update_fields'] = set(kwargs['update_fields']) | {'enabled'}
        result = super().save(*args, **kwargs)
        if self.status == 'approved' and (not self.scope_all or self.visibility != 'public'
                or self.link_policy != 'allow' or self.contact_policy != 'allow' or self.is_paid_material):
            AccountAssistant.objects.filter(workspace_id=self.workspace_id, protect_history=False).update(protect_history=True)
        return result


class AIKnowledgeTraining(models.Model):
    """Resumable analysis task; proposed records stay in AIKnowledge, never a parallel KB."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey('workspaces.Workspace', on_delete=models.CASCADE, related_name='knowledge_training')
    source = models.CharField(max_length=500)
    chunks = models.JSONField(default=list)
    cursor = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, default='queued', choices=[('queued', 'В очереди'), ('running', 'Анализ'), ('done', 'Готово'), ('failed', 'Ошибка'), ('stopped', 'Остановлено')])
    warnings = models.JSONField(default=list, blank=True)
    error = models.CharField(max_length=300, blank=True)
    lease_until = models.DateTimeField(null=True, blank=True)
    lease_token = models.UUIDField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    retry_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=['status', 'created_at'], name='ai_training_queue_idx')]

    @property
    def progress(self):
        return round(100 * self.cursor / len(self.chunks)) if self.chunks else 100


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
