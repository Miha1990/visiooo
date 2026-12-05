"""Bounded, rebuildable WebP previews; original images remain immutable."""
from io import BytesIO
import os
from pathlib import Path
import tempfile
from PIL import Image
from .images import private_storage

PREVIEW_SIZE = 640


def preview_key(key):
    return key + '.preview-640.webp'


def cached_preview(key, opener):
    storage=private_storage()
    if storage.exists(key): return key
    with opener() as stream, Image.open(stream) as image:
        image.thumbnail((PREVIEW_SIZE,PREVIEW_SIZE),Image.Resampling.LANCZOS)
        clean=Image.new('RGB',image.size,'white')
        rgba=image.convert('RGBA');clean.paste(rgba,mask=rgba.getchannel('A'))
        output=BytesIO();clean.save(output,'WEBP',quality=76,method=4)
    target=Path(storage.path(key));target.parent.mkdir(parents=True,exist_ok=True)
    temporary=None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent,prefix='.preview-',delete=False) as file:
            temporary=file.name;file.write(output.getvalue())
        # Concurrent first requests never expose an incomplete image.
        os.replace(temporary,target)
    finally:
        if temporary and os.path.exists(temporary):os.unlink(temporary)
    return key


def asset_preview(asset):
    if asset.kind!='image' or max(asset.width,asset.height)<=PREVIEW_SIZE:return asset.object_key
    return cached_preview(preview_key(asset.object_key),lambda:private_storage().open(asset.object_key,'rb'))


def delete_photo_files(storage,key):
    storage.delete(preview_key(key));storage.delete(key)
