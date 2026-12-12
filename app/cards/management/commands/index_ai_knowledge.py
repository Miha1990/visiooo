from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from cards.ai_assistant import index_entry
from cards.ai_models import AIKnowledge
from cards.ai_provider import AIUnavailable


class Command(BaseCommand):
    help = 'Индексировать новые/изменённые знания через настроенную модель эмбеддингов.'

    def add_arguments(self, parser):
        parser.add_argument('--workspace', help='UUID аккаунта; без параметра обрабатываются все аккаунты.')
        parser.add_argument('--card', help='Совместимость: индексировать аккаунт, которому принадлежит UUID визитки.')

    def handle(self, *args, **options):
        entries = AIKnowledge.objects.filter(enabled=True, status='approved', visibility__in=['public', 'direct'], workspace__ai_assistant__config__enabled=True,
            workspace__chat_enabled=True, workspace__owner__is_active=True).exclude(
            workspace__ai_assistant__config__mode='off').filter(
            Q(indexed_at__isnull=True) | ~Q(embedding_model=settings.AI_EMBEDDING_MODEL))
        if options['card']:
            from cards.models import Card
            card = Card.objects.filter(pk=options['card']).first()
            entries = entries.filter(workspace_id=card.workspace_id) if card else entries.none()
        if options['workspace']:
            entries = entries.filter(workspace_id=options['workspace'])
        total = 0
        for entry in entries.iterator():
            try:
                total += index_entry(entry)
            except AIUnavailable:
                raise CommandError('ИИ недоступен или занят. Повторите индексацию позже.')
        self.stdout.write(f'Проиндексировано: {total}')
