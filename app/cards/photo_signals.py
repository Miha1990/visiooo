from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from .models import TemplatePhoto


@receiver(post_delete,sender=TemplatePhoto)
def remove_template_preview(sender,instance,**kwargs):
    from .images import private_storage
    from .photo_previews import preview_key
    key=preview_key(f'template-previews/{instance.pk}')
    transaction.on_commit(lambda:private_storage().delete(key),robust=True)
