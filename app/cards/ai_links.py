"""Resolve model link references to exact addresses from the permitted prompt."""
import re
from difflib import SequenceMatcher
from urllib.parse import urlsplit


URL = re.compile(r'https?://(?:\[[^\]\s]+\]|[^\s<>"\x27`\[\]]+)[^\s<>"\x27`\[\]]*', re.I)
REFERENCE = re.compile(r'\[\[LINK_\d+\]\]')


class UnverifiedLink(Exception):
    pass


def split_suffix(value):
    suffix = ''
    pairs = {')': '(', '}': '{'}
    while value:
        last = value[-1]
        unbalanced = last in pairs and value.count(last) > value.count(pairs[last])
        if last not in '.,!?;:…»”’' and not unbalanced:
            break
        value, suffix = value[:-1], last + suffix
    return value, suffix


def mask_links(text, registry):
    def replace(match):
        url, suffix = split_suffix(match.group())
        key = next((key for key, value in registry.items() if value == url), None)
        if key is None:
            key = f'[[LINK_{len(registry) + 1}]]'
            registry[key] = url
        return key + suffix
    return URL.sub(replace, text)


def restore_links(answer, registry):
    allowed = set(registry.values())

    def verify(match):
        url, suffix = split_suffix(match.group())
        if url in allowed:
            return url + suffix
        parsed = urlsplit(url)
        # A model ignoring reference instructions may still reproduce a URL.
        # Restore only a unique near-match from this request's permitted sources.
        candidates = [known for known in allowed if urlsplit(known).netloc == parsed.netloc
                      and urlsplit(known).path.rsplit('/', 1)[0] == parsed.path.rsplit('/', 1)[0]
                      and SequenceMatcher(None, known, url, autojunk=False).ratio() >= .9]
        if len(candidates) != 1:
            raise UnverifiedLink('Нет однозначной ссылки в источнике')
        return candidates[0] + suffix

    answer = URL.sub(verify, answer)
    def resolve(match):
        if match.group() not in registry:
            raise UnverifiedLink('Неизвестный номер ссылки')
        return registry[match.group()]
    return REFERENCE.sub(resolve, answer)


def limit_answer(answer, limit):
    """The character limit must never cut a signed URL in half."""
    end = min(len(answer), limit)
    for match in URL.finditer(answer):
        if match.start() < end < match.end():
            end = match.start()
            break
    return answer[:end].rstrip()
