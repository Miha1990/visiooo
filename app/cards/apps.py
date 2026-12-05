from django.apps import AppConfig


class CardsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'cards'
    verbose_name = 'Визитки'

    def ready(self):
        from . import photo_signals  # noqa: F401
