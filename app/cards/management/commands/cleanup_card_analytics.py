from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from cards.analytics import MOSCOW
from cards.models import CardTrafficDay, CardVisitorDay, SiteTrafficDay, SiteVisitorDay


class Command(BaseCommand):
    help = 'Удалить статистику сайта и подробную статистику визиток старше 400 дней, сохранив общие суммы просмотров визиток.'

    def handle(self, **options):
        cutoff = timezone.localdate(timezone=MOSCOW) - timedelta(days=400)
        removed = 0
        for model in (CardTrafficDay, CardVisitorDay, SiteTrafficDay, SiteVisitorDay):
            count, _ = model.objects.filter(day__lt=cutoff).delete()
            removed += count
        self.stdout.write(f'Удалено записей подробной статистики: {removed}')
