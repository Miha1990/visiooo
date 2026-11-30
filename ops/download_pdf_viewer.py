"""Vendor Mozilla's pinned legacy viewer, including local fonts and Russian UI."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

VERSION = '6.5.438'
URL = f'https://github.com/mozilla/pdf.js/releases/download/v{VERSION}/pdfjs-{VERSION}-legacy-dist.zip'
DEST = Path(__file__).resolve().parents[1] / 'app' / 'static' / 'vendor' / f'pdfjs-{VERSION}'


def customize(folder):
    html = folder / 'web' / 'viewer.html'
    source = html.read_text(encoding='utf-8')
    source = source.replace('<title>PDF.js viewer</title>', '<title>Просмотр PDF — Visiooo</title>')
    source = source.replace('connect-src * blob: data:', "connect-src 'self' blob: data:")
    source = source.replace('</head>', '<meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer">\n'
                            '<link rel="stylesheet" href="../../../pdf-viewer.css">\n'
                            '<script src="../../../pdf-viewer-config.js"></script>\n</head>')
    source = source.replace('class="toolbarHorizontalGroup hiddenMediumView">\n                  <button id="printButton"',
                            'class="toolbarHorizontalGroup visiooo-pdf-actions">\n                  <button id="printButton"')
    html.write_text(source, encoding='utf-8')
    (folder / 'web' / 'locale' / 'locale.json').write_text(json.dumps({'en-us':'en-US/viewer.ftl','ru':'ru/viewer.ftl'})+'\n', encoding='utf-8')


if __name__ == '__main__':
    with urlopen(Request(URL, headers={'User-Agent': 'Visiooo-PDF-viewer'}), timeout=60) as response:
        data = response.read(80 * 1024 * 1024)
    files = []
    with ZipFile(BytesIO(data)) as archive:
        for entry in archive.infolist():
            name = entry.filename
            if entry.is_dir() or name.endswith(('.map', '.pdf')):
                continue
            if '/locale/' in name and name not in ('web/locale/locale.json', 'web/locale/en-US/viewer.ftl', 'web/locale/ru/viewer.ftl'):
                continue
            path = (DEST / name).resolve()
            if not path.is_relative_to(DEST.resolve()):
                raise ValueError('Unexpected archive path')
            path.parent.mkdir(parents=True, exist_ok=True)
            content = archive.read(entry)
            path.write_bytes(content)
            files.append({'file': name, 'sha256': hashlib.sha256(content).hexdigest()})
    customize(DEST)
    for record in files:
        record['local_sha256'] = hashlib.sha256((DEST / record['file']).read_bytes()).hexdigest()
    (DEST / 'SOURCES.json').write_text(json.dumps({'version':VERSION,'source':URL,
        'archive_sha256':hashlib.sha256(data).hexdigest(),'files':files},indent=2)+'\n',encoding='utf-8')
    print(f'PDF.js {VERSION}: {len(files)} files, {sum((DEST / f["file"]).stat().st_size for f in files)} bytes')
