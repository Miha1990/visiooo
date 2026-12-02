"""Create an editable buyer example without publishing it to the catalog."""
from copy import deepcopy
from pathlib import Path
from uuid import UUID

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from cards.button_builder import clean_buttons
from cards.designs import BLOCKS, DEFAULT
from cards.images import normalize_image, private_storage
from cards.models import Asset, CardTemplate
from cards.template_cards import start_editor
from cards.validation import validate_content
from workspaces.models import Workspace


DRAFT_ID = UUID('9541466e-59cf-45c6-9906-2a946c930b6a')


def buyer_content():
    design = deepcopy(DEFAULT)
    design.update(accent='#283F38', background='#FFFFFF', text='#202824',
                  caption='ПЕРСОНАЛЬНЫЙ БАЙЕР · РОСТОВ-НА-ДОНУ',
                  nameSize=34, coverHeight=220, radius=18, buttonColumns=2,
                  gap=20, saveLabel='Сохранить контакт байера')
    design['blocks'] = [key for key, _ in BLOCKS]
    design['hidden'] = ['avatar', 'socials', 'video', 'document']
    return {
        'schemaVersion': 1, 'name': 'Ваш персональный байер',
        'title': 'Подбор · Выкуп · Доставка', 'company': 'Ростов-на-Дону',
        'template': 'classic', 'accent': design['accent'], 'links': [], 'design': design,
        'bio': 'Помогу найти одежду, обувь и аксессуары под ваш стиль и бюджет. '
               'От первой идеи до получения покупки — на связи на каждом этапе.',
        'textBlocks': [
            {'id': 'text-ba000001', 'text': 'ЧТО МОЖНО ЗАКАЗАТЬ\n'
             'Одежда — подбор моделей, размеров и готовых образов.\n'
             'Обувь — поиск нужной пары и согласование размерной сетки.\n'
             'Сумки и аксессуары — поиск деталей, которые дополнят ваш гардероб.'},
            {'id': 'text-ba000002', 'text': 'КАК ПРОХОДИТ ЗАКАЗ\n'
             '1. Пришлите фото, ссылку или описание желаемой вещи.\n'
             '2. Согласуем варианты, стоимость, комиссию и сроки доставки.\n'
             '3. После вашего подтверждения организуем выкуп и доставку.\n'
             'Условия и итоговая стоимость согласовываются до оплаты.'},
            {'id': 'text-ba000003', 'text': 'СВЯЖИТЕСЬ СО МНОЙ\n'
             'Личный заказ — в WhatsApp или Telegram. Новинки и подборки — '
             'в Instagram и группе Telegram.\n'
             'Контакты ниже демонстрационные: замените их своими перед публикацией. '
             'Фотографии иллюстрируют категории услуг.'},
        ],
        'buttonLayout': 'tiles',
        'buttons': clean_buttons([
            {'kind': 'whatsapp', 'label': 'WhatsApp · пример', 'value': '+79990000000'},
            {'kind': 'telegram', 'label': 'Telegram · пример', 'value': 'buyer_example'},
            {'kind': 'instagram', 'label': 'Instagram · пример', 'value': 'buyer_example'},
            {'kind': 'telegram', 'label': 'Группа Telegram · пример', 'value': 'buyer_example_group'},
            {'kind': 'max', 'label': 'MAX · пример', 'value': 'https://max.ru/buyer_example'},
        ]),
        'business': {'status': 'График для примера · заказы онлайн', 'timezone': 'Europe/Moscow',
                     'hours': [{'day': day, 'open': '10:00', 'close': '19:00'} for day in range(5)]
                              + [{'day': 5, 'open': '11:00', 'close': '16:00'}]},
        'map': {'title': 'Ростов-на-Дону', 'address': 'Ростов-на-Дону · работаю онлайн. Встречи по договорённости.'},
        'layout': {'order': ['cover', 'identity', 'bio', 'text-ba000001', 'carousel',
                             'text-ba000002', 'text-ba000003', 'contacts', 'business', 'map', 'save'],
                   'carousel': {'visible': 1.5, 'height': 280, 'fit': 'cover', 'aspect': 'custom'}},
        'typography': {'font': 'golos', 'fields': {
            'name': {'font': 'lora', 'fontWeight': 'bold', 'align': 'left'},
            **{key: {'fontSize': 16, 'align': 'left'} for key in
               ('bio', 'text-ba000001', 'text-ba000002', 'text-ba000003')},
        }},
    }


class Command(BaseCommand):
    help = 'Create the buyer template draft with illustrative service photos; never publishes it.'

    def add_arguments(self, parser):
        parser.add_argument('--workspace', required=True, type=UUID,
                            help='Workspace UUID whose storage will hold the draft photos.')

    def handle(self, *args, **options):
        workspace = Workspace.objects.select_related('owner').filter(pk=options['workspace']).first()
        if workspace is None:
            raise CommandError('Workspace not found.')
        existing = CardTemplate.objects.filter(pk=DRAFT_ID).first()
        if existing:
            self.stdout.write(f'Draft already exists; no changes: /control/templates/{existing.pk}')
            return
        folder = Path(settings.BASE_DIR) / 'static/examples/buyer'
        photos = []
        for name in ('selection', 'shoes', 'accessories'):
            path = folder / f'{name}.webp'
            if not path.is_file():
                raise CommandError(f'Missing photo: {path}')
            photos.append(normalize_image(ContentFile(path.read_bytes(), name=path.name)))
        storage = private_storage()
        saved = []
        try:
            with transaction.atomic():
                workspace = Workspace.objects.select_for_update().get(pk=workspace.pk)
                from django.db.models import Sum
                from cards.models import ButtonIconAsset
                from cards.services import active_subscription
                used = sum(model.objects.filter(workspace=workspace).aggregate(n=Sum('bytes'))['n'] or 0
                           for model in (Asset, ButtonIconAsset))
                limit = (50 if active_subscription(workspace) else 10) * 1024 * 1024
                if used + sum(len(data) for data, _, _ in photos) > limit:
                    raise CommandError('Not enough space for the draft photos.')
                item = CardTemplate.objects.create(
                    pk=DRAFT_ID, name='Байер · Ростов-на-Дону', category='Услуги',
                    description='Подбор, выкуп и доставка одежды, обуви и аксессуаров.',
                    draft=deepcopy(buyer_content()['design']), status='draft')
                card = start_editor(workspace.owner, item)
                assets = []
                for index, (data, width, height) in enumerate(photos):
                    key = storage.save(f'{workspace.pk}/buyer-{card.pk}-{index}.webp', ContentFile(data))
                    saved.append(key)
                    asset = Asset.objects.create(workspace=workspace, object_key=key,
                                                 bytes=len(data), width=width, height=height)
                    assets.append(str(asset.pk))
                content = buyer_content()
                content.update(headerAssetId=assets[0], galleryAssetIds=assets)
                validate_content(content, workspace=workspace)
                card.draft = content
                card.save(update_fields=['draft', 'updated_at'])
        except Exception:
            for key in saved:
                storage.delete(key)
            raise
        self.stdout.write(self.style.SUCCESS('Buyer draft created. Not published.'))
        self.stdout.write(f'Editor: /app/cards/{card.pk}/edit')
        self.stdout.write(f'Preview: /app/cards/{card.pk}/edit?view=preview')
