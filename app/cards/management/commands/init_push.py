import os
from django.core.management.base import BaseCommand
from workspaces.push import key_file, public_key


class Command(BaseCommand):
    help = 'Создать постоянный ключ Web Push, если его ещё нет. Существующий ключ не меняется.'

    def handle(self, **options):
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives import serialization
        path = key_file()
        path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():
            key = ec.generate_private_key(ec.SECP256R1())
            data = key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
            try:
                with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as stream:
                    stream.write(data)
            except FileExistsError:
                pass
        if not public_key():
            raise RuntimeError('Web Push key is unavailable')
        self.stdout.write('Ключ Web Push готов.')
