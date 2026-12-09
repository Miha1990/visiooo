"""Read-only MAX TLS/token check; never sends messages or prints credentials."""
import json
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, Request, build_opener

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from cards.max_bot import MaxError, NoRedirect, network_error, ssl_context


class Command(BaseCommand):
    help = 'Проверить HTTPS и токен общего бота MAX без отправки сообщений.'

    def add_arguments(self, parser):
        parser.add_argument('--without-token', action='store_true', help='Проверить только HTTPS; HTTP 401 считается успешной проверкой TLS.')

    def handle(self, **options):
        no_token = options['without_token']
        if not no_token and not settings.MAX_BOT_TOKEN:
            raise CommandError('MAX_BOT_TOKEN не настроен. Для проверки только HTTPS добавьте --without-token.')
        headers = {} if no_token else {'Authorization': settings.MAX_BOT_TOKEN}
        request = Request('https://platform-api2.max.ru/me', headers=headers)
        try:
            with build_opener(NoRedirect(), HTTPSHandler(context=ssl_context())).open(request, timeout=10) as response:
                raw = response.read(65537)
            if len(raw) > 65536:
                raise ValueError
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError
            if not no_token and (data.get('is_bot') is not True or data.get('username') != settings.MAX_BOT_USERNAME):
                raise CommandError('HTTPS работает, но токен и MAX_BOT_USERNAME не соответствуют одному боту.')
        except HTTPError as error:
            if no_token and error.code == 401:
                self.stdout.write(self.style.SUCCESS('HTTPS MAX: OK. HTTP 401 ожидаем без токена.'))
                return
            raise CommandError(f'HTTPS MAX: OK. Bot API вернул HTTP {error.code}; проверьте настройки бота.') from None
        except (URLError, OSError) as error:
            raise CommandError(str(network_error(error))) from None
        except MaxError as error:
            raise CommandError(str(error)) from None
        except (ValueError, KeyError, TypeError):
            raise CommandError('HTTPS работает, но MAX вернул некорректный ответ.') from None
        self.stdout.write(self.style.SUCCESS('HTTPS MAX: OK. Настройки бота: OK.' if not no_token else 'HTTPS MAX: OK.'))
