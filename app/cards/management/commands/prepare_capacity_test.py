"""Build realistic public cards strictly in the isolated capacity database."""
from datetime import timedelta
from io import BytesIO
import os
import random
import secrets
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.core.files.storage import FileSystemStorage
from django.utils import timezone
from PIL import Image
from accounts.models import User
from billing.models import Subscription
from workspaces.models import Workspace, Membership
from cards.models import Asset, Card, empty_content
from cards.services import publish_card


class Command(BaseCommand):
    help = 'Create 20 photo cards in visiooo_capacity only; prints CARD_PATHS.'

    def handle(self, **options):
        if os.environ.get('CAPACITY_TEST_MODE') != 'true' or settings.DATABASES['default']['NAME'] != 'visiooo_capacity':
            raise CommandError('Refusing fixture creation outside the isolated visiooo_capacity database.')
        user = User(email=f'capacity-{secrets.token_hex(8)}@example.test', email_verified_at=timezone.now())
        user.set_unusable_password()
        user.save()
        space = Workspace.objects.create(owner=user)
        Membership.objects.create(user=user, workspace=space)
        Subscription.objects.create(workspace=space, status='active', paid_until=timezone.now()+timedelta(days=1))
        storage = FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT)
        images = []
        rng = random.Random(42)
        for _ in range(3):
            image = Image.frombytes('RGB', (800, 600), rng.randbytes(800*600*3))
            output = BytesIO();image.save(output, 'WEBP', quality=65)
            data = output.getvalue()
            key = storage.save(f'{space.pk}/{secrets.token_hex(16)}.webp', ContentFile(data))
            images.append(str(Asset.objects.create(workspace=space, object_key=key, bytes=len(data), width=800, height=600).pk))
        paths = []
        for index in range(20):
            content = {**empty_content(), 'name': f'Capacity visitor card {index+1}',
                       'bio': 'Contacts, documents and photos in one place. '*12,
                       'avatarAssetId': images[0], 'galleryAssetIds': images,
                       'links': [{'label': f'Contact {n+1}', 'url': f'https://example.test/contact/{n+1}'} for n in range(8)]}
            card = Card.objects.create(workspace=space, draft=content)
            publish_card(user, card.pk, card.draft_version)
            paths.append(f'/c/{card.public_id}')
        self.stdout.write(','.join(paths))
