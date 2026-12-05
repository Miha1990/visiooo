"""Read-only HTTP checks after deployment; also usable against the public HTTPS URL."""
import argparse
import json
import sys
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'script' and attrs.get('src'):
            self.urls.add(attrs['src'])
        if tag == 'link' and attrs.get('rel') in ('stylesheet', 'icon') and attrs.get('href'):
            self.urls.add(attrs['href'])


def check_release(base_url, host=None, revision=None):
    base_url = base_url.rstrip('/') + '/'
    base = urlsplit(base_url)
    if base.scheme not in ('http', 'https') or not base.netloc or base.path != '/' or base.query or base.fragment:
        raise ValueError('Укажите корневой HTTP(S) адрес сайта.')
    opener = build_opener(NoRedirect())
    headers = {'User-Agent': 'Visiooo-release-check/1', 'X-Forwarded-Proto': 'https'}
    if host:
        headers['Host'] = host

    def get(path, expected_type):
        try:
            response = opener.open(Request(urljoin(base_url, path), headers=headers), timeout=10)
        except HTTPError as error:
            error.close()
            raise
        with response:
            if response.status != 200 or not response.headers.get_content_type().startswith(expected_type):
                raise ValueError(f'{path}: неверный статус или тип содержимого')
            body = response.read(8 * 1024 * 1024 + 1)
        if not body or len(body) > 8 * 1024 * 1024:
            raise ValueError(f'{path}: пустой или слишком большой ответ')
        return body

    ready = json.loads(get('/health/ready', 'application/json'))
    if not isinstance(ready, dict) or ready.get('status') != 'ok' or (revision and ready.get('revision') != revision):
        raise ValueError('Проверка готовности не прошла или запущена другая версия приложения.')
    assets = Assets()
    for path in ('/', '/accounts/login', '/accounts/register', '/pricing'):
        assets.feed(get(path, 'text/html').decode('utf-8'))
    urls = set()
    for asset in assets.urls:
        parsed = urlsplit(urljoin(base_url, asset))
        if (parsed.scheme, parsed.netloc) == (base.scheme, base.netloc) and parsed.path.startswith('/static/'):
            urls.add(parsed.path)
    if not any(path.endswith('.css') for path in urls) or not any(path.endswith('.js') for path in urls):
        raise ValueError('В страницах отсутствуют локальные стили или скрипты.')
    for path in sorted(urls):
        expected = 'text/css' if path.endswith('.css') else ('text/javascript', 'application/javascript') if path.endswith('.js') else 'image/'
        body = get(path, expected)
        if path.endswith('.js') and body.lstrip().lower().startswith((b'<!doctype', b'<html')):
            raise ValueError(f'{path}: вместо JavaScript возвращается HTML')
    manifest = json.loads(get('/manifest.webmanifest', 'application/manifest+json'))
    if not isinstance(manifest, dict) or not manifest.get('icons') or not manifest.get('start_url'):
        raise ValueError('Манифест приложения неполный.')
    return len(urls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', required=True)
    parser.add_argument('--host')
    parser.add_argument('--revision')
    args = parser.parse_args()
    try:
        count = check_release(args.base_url, args.host, args.revision)
    except (OSError, URLError, ValueError) as error:
        print(f'Проверка выпуска не пройдена: {error}', file=sys.stderr)
        return 1
    print(f'Проверка выпуска пройдена: готовность, версия, 4 страницы, {count} файлов статики и манифест.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
