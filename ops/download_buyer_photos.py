"""Download the illustrative photographs used in the buyer draft."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen

from PIL import Image

PHOTOS = {
    'selection': 'photo-1441986300917-64674bd600d8',
    'shoes': 'photo-1542291026-7eec264c27ff',
    'accessories': 'photo-1584917865442-de89df76afd3',
}
DESTINATION = Path(__file__).resolve().parents[1] / 'app/static/examples/buyer'


def download(item):
    name, photo = item
    url = f'https://images.unsplash.com/{photo}?auto=format&fit=crop&w=1200&q=85'
    with urlopen(url, timeout=30) as response:
        image = Image.open(BytesIO(response.read())).convert('RGB')
    image.save(DESTINATION / f'{name}.webp', 'WEBP', quality=85)
    return name


if __name__ == '__main__':
    DESTINATION.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        print(list(pool.map(download, PHOTOS.items())))
