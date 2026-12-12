"""Keyword matching and safe article answers, ported from SPCh's contact chat."""
import re
import unicodedata
import uuid
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit
from django.core.exceptions import ValidationError

RICH_PREFIX = '<!--spch-rich-v1-->'


def normalize_trigger(value):
    value = unicodedata.normalize('NFKC', value).lower().replace('ё', 'е')
    result = []
    for char in value:
        code = ord(char)
        if char in '\ufe0e\ufe0f' or 0x1f3fb <= code <= 0x1f3ff:
            continue
        if char.isalnum() or char == '\u200d':
            result.append(char)
        elif 0x1f000 <= code <= 0x1faff or 0x2600 <= code <= 0x27bf:
            result.append(' ' + char + ' ')
        else:
            result.append(' ')
    return ' '.join(''.join(result).split())


def web_url(value):
    try:
        return isinstance(value, str) and not re.search(r'[\s\x00-\x1f\\]', value) and \
            urlsplit(value).scheme.lower() in ('http', 'https') and bool(urlsplit(value).netloc)
    except ValueError:
        return False


class AnswerCleaner(HTMLParser):
    tags = {'p','div','br','span','strong','b','em','i','u','s','strike','ul','ol','li','blockquote','h2','h3','a','img'}
    styles = {'text-align': {'left','right','center','justify'}, 'font-weight': {'bold','700','400','normal'},
              'font-style': {'normal','italic'}, 'text-decoration': {'underline','line-through'}}

    def __init__(self, workspace=None):
        super().__init__(convert_charrefs=True)
        self.output, self.text, self.stack = [], [], []
        self.images, self.skip, self.workspace = 0, 0, workspace

    def handle_starttag(self, tag, attrs):
        if tag in ('script','style','iframe','object','svg','math','template'):
            self.skip += 1
        if self.skip or tag not in self.tags:
            return
        attrs = dict(attrs)
        safe = {}
        if tag == 'a':
            if web_url(attrs.get('href', '')):
                safe = {'href':attrs['href'], 'target':'_blank', 'rel':'noopener noreferrer'}
                if attrs.get('data-chat-button') == 'true':
                    safe['data-chat-button'] = 'true'
        elif tag == 'img':
            src = attrs.get('src', '')
            match = re.fullmatch(r'/chat-images/([a-f0-9-]{36})\.webp', src)
            if not match:
                return
            if self.workspace:
                from .models import CardChatImage
                if not CardChatImage.objects.filter(pk=match[1], workspace=self.workspace).exists():
                    raise ValidationError('Изображение ответа недоступно в этом аккаунте.')
            safe = {'src':src, 'alt':attrs.get('alt','')[:240], 'loading':'lazy'}
            self.images += 1
        style = []
        for declaration in attrs.get('style', '').split(';'):
            key, _, value = declaration.partition(':')
            if value.strip() in self.styles.get(key.strip().lower(), set()):
                style.append(f'{key.strip().lower()}:{value.strip()}')
        if style:
            safe['style'] = ';'.join(style)
        self.output.append('<' + tag + ''.join(f' {k}="{escape(v, quote=True)}"' for k,v in safe.items()) + '>')
        if tag not in ('br', 'img'):
            self.stack.append(tag)
            if len(self.stack) > 100:
                raise ValidationError('Слишком сложное форматирование ответа.')

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in ('br', 'img'):
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag in ('script','style','iframe','object','svg','math','template') and self.skip:
            self.skip -= 1
            return
        if not self.skip and tag in self.stack:
            while self.stack:
                current = self.stack.pop()
                self.output.append(f'</{current}>')
                if current == tag:
                    break

    def handle_data(self, data):
        if not self.skip:
            self.output.append(escape(data))
            self.text.append(data)


def sanitize_answer(value, workspace=None):
    if not isinstance(value, str) or not value.strip():
        raise ValidationError('Добавьте ответ: текст, картинку или кнопку.')
    if not value.startswith(RICH_PREFIX):
        if len(value) > 4000:
            raise ValidationError('Текст ответа — до 4000 символов.')
        return value.strip()
    if len(value) > 30000:
        raise ValidationError('Ответ слишком большой. Сократите форматирование.')
    cleaner = AnswerCleaner(workspace)
    cleaner.feed(value[len(RICH_PREFIX):])
    cleaner.close()
    if len(''.join(cleaner.text)) > 4000 or cleaner.images > 10:
        raise ValidationError('В ответе допускаются до 4000 символов текста и 10 картинок.')
    if not ''.join(cleaner.text).strip() and not cleaner.images:
        raise ValidationError('Добавьте текст или картинку ответа.')
    return RICH_PREFIX + ''.join(cleaner.output) + ''.join(f'</{tag}>' for tag in reversed(cleaner.stack))


def validate_chatbot(raw, workspace=None):
    if not isinstance(raw, dict) or type(raw.get('enabled')) is not bool:
        raise ValidationError('Проверьте настройки чат-бота.')
    result = {'enabled':raw['enabled']}
    ai = raw.get('ai', {'enabled': False, 'prompt': ''})
    if (not isinstance(ai, dict) or type(ai.get('enabled')) is not bool
            or not isinstance(ai.get('prompt', ''), str) or len(ai.get('prompt', '')) > 6000):
        raise ValidationError('Проверьте настройки ИИ: инструкция — до 6000 символов.')
    result['ai'] = {'enabled': ai['enabled'], 'prompt': ai.get('prompt', '').strip()}
    for key, limit in [('title',60), ('welcome',2000), ('fallback',2000)]:
        value = raw.get(key)
        if not isinstance(value,str) or not value.strip() or len(value) > limit:
            raise ValidationError('Заполните название, приветствие и ответ на неизвестное сообщение.')
        result[key] = value.strip()
    rules = raw.get('rules')
    if not isinstance(rules,list) or len(rules) > 100:
        raise ValidationError('Добавьте не более 100 ответов.')
    seen, ids, result['rules'] = set(), set(), []
    for rule in rules:
        if not isinstance(rule,dict) or not isinstance(rule.get('triggers'),list) or not 1 <= len(rule['triggers']) <= 10:
            raise ValidationError('У каждого ответа должно быть от 1 до 10 кодовых слов.')
        triggers = []
        for word in rule['triggers']:
            if not isinstance(word,str) or not word.strip() or len(word) > 80 or not normalize_trigger(word):
                raise ValidationError('Кодовое слово — до 80 символов, с буквами, цифрами или смайликами.')
            normalized = normalize_trigger(word)
            if normalized in seen:
                raise ValidationError(f'Кодовое слово «{word}» уже используется.')
            seen.add(normalized)
            triggers.append(word.strip())
        key = rule.get('id', '')
        if not isinstance(key,str) or not re.fullmatch(r'[\w-]{1,80}',key) or key in ids:
            key = str(uuid.uuid4())
        ids.add(key)
        result['rules'].append({'id':key,'triggers':triggers,'answer':sanitize_answer(rule.get('answer'),workspace),
                                'enabled':rule.get('enabled') is not False})
    return result


def chatbot_reply(bot, message, *, history=(), allow_ai=True):
    message = message_text(message, 1000)
    padded = ' ' + normalize_trigger(message) + ' '
    best, length = None, 0
    for rule in bot['rules']:
        if rule['enabled']:
            for trigger in rule['triggers']:
                normalized = normalize_trigger(trigger)
                if len(normalized) > length and f' {normalized} ' in padded:
                    best, length = rule, len(normalized)
    if best:
        return {'answer': best['answer'], 'matched': True}
    if allow_ai and bot.get('ai', {}).get('enabled'):
        from .ollama import generate_reply, OllamaUnavailable
        try:
            return {'answer': generate_reply(bot['ai'].get('prompt', ''), message, history),
                    'matched': True, 'source': 'ollama'}
        except OllamaUnavailable:
            return {'answer': bot['fallback'], 'matched': False, 'source': 'fallback'}
    return {'answer': bot['fallback'], 'matched': False}


def message_text(value, limit=4000):
    if not isinstance(value,str) or not value.strip() or len(value) > limit or '\x00' in value:
        raise ValidationError(f'Введите сообщение до {limit} символов.')
    return value.strip()
