"""Render the published profile with the same templates, CSS and layout as the card.

Chromium receives a self-contained local document, never a public/user URL.
"""
import base64
from copy import deepcopy
from io import BytesIO
import mimetypes
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.staticfiles import finders
from django.template.loader import render_to_string
from PIL import Image

from .images import private_storage
from .models import Asset, TemplatePhoto

VERSION = 'profile-v3'
WIDTH = 420
CSS = ('app.css', 'card-typography.css', 'designs.css', 'mobile.css',
       'card-layout.css', 'catalogue-cards.css', 'card-responsive.css',
       'card-block-settings.css', 'card-image-actions.css', 'card-background.css',
       'card-avatar-crop.css', 'mobile-cover.css')
JS = ('card-typography.js', 'card-responsive.js', 'card-layout.js',
      'card-block-settings.js', 'card-background.js')


def data_uri(data, mime):
    return 'data:' + mime + ';base64,' + base64.b64encode(data).decode('ascii')


def static_file(name):
    path = finders.find(name)
    if not path:
        raise RuntimeError('Missing card snapshot static resource: ' + name)
    return Path(path)


def document(card):
    source = card.published_revision.content
    # Only profile fields enter the snapshot. No contacts or draft data.
    fields = ('name', 'title', 'template', 'accent', 'design', 'layout', 'typography',
              'avatarAssetId', 'headerAssetId', 'logoAssetId', 'backgroundAssetId',
              'blockSettings', 'blockTitles')
    content = {key: deepcopy(source[key]) for key in fields if key in source}
    fragment = render_to_string('cards/fragment.html', {'card': card, 'content': content})
    images = {}
    for slot in ('avatar', 'header', 'logo', 'background'):
        pk = content.get(slot + 'AssetId')
        if pk:
            asset = Asset.objects.filter(pk=pk, workspace_id=card.workspace_id, kind='image').first()
            if asset:
                try:
                    with private_storage().open(asset.object_key, 'rb') as stream:
                        images[f'/c/{card.public_id}/assets/{pk}'] = data_uri(stream.read(), 'image/webp')
                except OSError:
                    pass
        pk = content.get('design', {}).get('images', {}).get(slot)
        if pk:
            photo = TemplatePhoto.objects.filter(pk=pk).first()
            if photo:
                images[f'/template-photos/{pk}.webp'] = data_uri(bytes(photo.image), 'image/webp')
    # Unknown resources cannot make browser requests (including user-supplied URLs).
    fragment = re.sub(r'\bsrc="([^"]*)"', lambda m: 'src="' + images.get(urlsplit(m[1]).path, 'data:,') + '"', fragment)
    styles = []
    for name in CSS:
        def resource(match):
            target = match[1].strip('\'" ')
            if target.startswith('/static/'):
                target = target[8:]
            # Font resources are the only external CSS dependencies used here.
            if not re.fullmatch(r'fonts/[\w.-]+\.(?:ttf|woff2?)', target):
                return 'url(data:,)'
            path = static_file(target)
            return 'url(' + data_uri(path.read_bytes(), mimetypes.guess_type(target)[0] or 'font/ttf') + ')'
        styles.append(re.sub(r'url\(([^)]+)\)', resource, static_file(name).read_text(encoding='utf-8')))
    scripts = ''.join('<script>' + static_file(name).read_text(encoding='utf-8') + '</script>' for name in JS)
    return '''<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; font-src data:">
<style>''' + '\n'.join(styles) + '''
html,body.public-page{margin:0!important;padding:0!important;display:block!important;width:420px!important;min-height:0!important}
body.public-page>main{margin:0!important;padding:0!important;width:100%!important}
.contact-card{margin:0!important;max-width:100%!important;box-shadow:none!important}
[data-design-block="identity"],[data-layout-block="identity"]{width:100%!important;max-width:100%!important;box-sizing:border-box;text-align:center!important;--text-align:center}
.contact-card[data-canvas-enabled="true"] [data-design-block="identity"]{left:0!important;padding-inline:16px}
[data-preview="name"],[data-preview="title"]{text-align:center!important;--text-align:center!important}
*,*::before,*::after{animation:none!important;transition:none!important}
</style></head><body class="public-page"><main>''' + fragment + '''</main>
<script>
for(const el of document.querySelectorAll('[data-design-block],[data-layout-block],[data-content-block]')){
 const role=el.dataset.designBlock||el.dataset.layoutBlock||el.dataset.contentBlock;
 if(!['cover','avatar','identity'].includes(role))el.remove();
}
for(const el of document.querySelectorAll('.contact-save-group,[data-primary-action],.canvas-business,.contact-company'))el.remove();
</script>''' + scripts + '''<script>
setTimeout(()=>{
 let bottom=0;
 for(const el of document.querySelectorAll('.contact-cover,.contact-avatar:not(.avatar-photo),[data-preview="name"],[data-preview="title"]')){
  if(el.getClientRects().length&&!el.closest('[hidden]'))bottom=Math.max(bottom,el.getBoundingClientRect().bottom);
 }
 const height=Math.min(2000,Math.max(120,Math.ceil(bottom+24)));
 document.querySelector('.contact-card').style.minHeight=height+'px';
 const meta=document.createElement('meta');meta.name='max-snapshot-height';meta.content=height;document.head.append(meta);
},1500);
</script></body></html>'''


def chromium():
    configured = os.environ.get('CARD_SNAPSHOT_CHROME')
    candidates = [configured] if configured else [shutil.which('chromium'), shutil.which('chromium-browser'),
                  shutil.which('google-chrome'), r'C:\Program Files\Google\Chrome\Application\chrome.exe']
    for path in candidates:
        if path and Path(path).is_file():
            return str(path)
    raise RuntimeError('Chromium is required for card snapshots')


def artwork(card):
    html = document(card)
    with TemporaryDirectory(prefix='visiooo-profile-') as directory:
        root = Path(directory)
        page, screenshot = root / 'card.html', root / 'card.png'
        page.write_text(html, encoding='utf-8')
        args = [chromium(), '--headless', '--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage',
                '--hide-scrollbars', '--no-first-run', '--no-default-browser-check',
                '--host-resolver-rules=MAP * ~NOTFOUND', '--disable-background-networking',
                '--user-data-dir=' + str(root / 'profile'), '--window-size=420,2048',
                '--force-device-scale-factor=2', '--virtual-time-budget=3000',
                '--screenshot=' + str(screenshot), '--dump-dom', page.as_uri()]
        process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=os.name != 'nt')
        try:
            stdout, stderr = process.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True)
            else:
                import signal
                os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise RuntimeError('Card snapshot timed out') from None
        match = re.search(rb'<meta name="max-snapshot-height" content="(\d+)"', stdout)
        if process.returncode or not match or not screenshot.exists():
            raise RuntimeError('Card snapshot failed')
        height = min(2000, max(120, int(match[1]))) * 2
        with Image.open(screenshot) as image:
            output = BytesIO()
            image.crop((0, 0, WIDTH * 2, height)).convert('RGB').save(output, 'PNG', optimize=True)
            return output.getvalue()
