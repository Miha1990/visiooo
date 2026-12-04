import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from billing.notifications import send_pending
from workspaces.push import send_pending as send_push
from workspaces.push import cleanup as cleanup_push


class Command(BaseCommand):
    help = 'Отправить уведомления об оплатах и push владельцам аккаунтов; --watch запускает постоянную обработку.'

    def add_arguments(self, parser):
        parser.add_argument('--watch', action='store_true')

    def handle(self, *args, **options):
        last_cleanup = None
        while True:
            close_old_connections()
            if last_cleanup is None or time.monotonic()-last_cleanup > 3600:
                cleanup_push()
                last_cleanup = time.monotonic()
            sent, failed = send_pending()
            from workspaces.booking import queue_reminders
            queue_reminders()
            push_sent, push_failed = send_push()
            if push_sent or push_failed:
                self.stdout.write(f'Push: отправлено {push_sent}; отложено/отклонено {push_failed}.')
            if sent or failed or not options['watch']:
                self.stdout.write(f'Передано почтовому серверу: {sent}; отложено после ошибки: {failed}.')
            if not options['watch']:
                return
            time.sleep(15)
