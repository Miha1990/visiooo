"""Refresh bundled original OFL font files from a pinned Google Fonts commit."""
import hashlib
import json
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

DEST = Path(__file__).resolve().parents[1] / 'app' / 'static' / 'fonts'
FAMILIES = {
    'golostext': [('GolosText[wght].ttf', 'golos-text.ttf')],
    'montserrat': [('Montserrat[wght].ttf', 'montserrat.ttf')],
    'lora': [('Lora[wght].ttf', 'lora.ttf')],
    'oswald': [('Oswald[wght].ttf', 'oswald.ttf')],
}


def get(url):
    with urlopen(Request(url, headers={'User-Agent': 'Visiooo-font-vendor'}), timeout=30) as response:
        return response.read(10 * 1024 * 1024)


if __name__ == '__main__':
    commit = json.loads(get('https://api.github.com/repos/google/fonts/commits/main'))['sha']
    records = []
    DEST.mkdir(parents=True, exist_ok=True)
    for family, files in FAMILIES.items():
        for source, filename in [*files, ('OFL.txt', f'{family}-OFL.txt')]:
            url = f'https://raw.githubusercontent.com/google/fonts/{commit}/ofl/{family}/{quote(source)}'
            data = get(url)
            if source == 'OFL.txt':
                assert b'SIL OPEN FONT LICENSE Version 1.1' in data, family
            else:
                assert data[:4] in (b'\x00\x01\x00\x00', b'OTTO'), filename
            (DEST / filename).write_bytes(data)
            records.append({'file': filename, 'source': url, 'sha256': hashlib.sha256(data).hexdigest()})
            print(f'{filename}: {len(data)} bytes')
    (DEST / 'SOURCES.json').write_text(json.dumps({'commit': commit, 'license': 'SIL OFL 1.1', 'files': records}, indent=2)+'\n', encoding='utf-8')
