import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from cards.ai_worker import process_one
from cards.ai_assistant import index_entry
from cards.ai_models import AIKnowledge
from cards.ai_provider import AIUnavailable
from cards.ai_training import process_training_one
from django.conf import settings
from django.db.models import Q
from django.utils import timezone


class Command(BaseCommand):
    help = 'Обработать очередь ИИ существующего чата; --watch для постоянного запуска.'

    def add_arguments(self, parser):
        parser.add_argument('--watch', action='store_true')

    def handle(self, *args, **options):
        next_index = 0
        while True:
            close_old_connections()
            processed = process_one()
            if not processed:
                processed = process_training_one()
            if not processed and settings.AI_ENABLED and time.monotonic() >= next_index:
                entry = AIKnowledge.objects.filter(enabled=True, status='approved', visibility__in=['public', 'direct'], workspace__ai_assistant__config__enabled=True,
                    workspace__chat_enabled=True, workspace__owner__is_active=True).exclude(
                    workspace__ai_assistant__config__mode='off').filter(
                    Q(indexed_at__isnull=True) | ~Q(embedding_model=settings.AI_EMBEDDING_MODEL)).filter(
                    Q(retry_index_at__isnull=True) | Q(retry_index_at__lte=timezone.now())).first()
                if entry:
                    try:
                        index_entry(entry)
                        next_index = time.monotonic() + 2
                    except AIUnavailable:
                        next_index = time.monotonic() + 60
            if not options['watch']:
                self.stdout.write('Обработано задание.' if processed else 'Нет доступных заданий.')
                return
            if not processed:
                time.sleep(2)


