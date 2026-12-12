"""Estimated token budgets for Qwen prompts; never confuse UTF-8 bytes with tokens."""
import math
import re

from django.conf import settings
from django.core.cache import caches
from django.utils import timezone


SAFETY_TOKENS = 256
METHOD = 'Расчётная оценка: латиница ≈ 3 символа/токен, кириллица ≈ 2; не точный токенизатор Qwen.'


def estimate_tokens(text):
    total = 0
    for run in re.findall(r'[A-Za-z]+|[\u0400-\u052f]+|[0-9]+|\s+|.', text, re.S):
        if run.isspace():
            total += run.count('\n') + math.ceil((len(run) - run.count('\n')) / 8)
        elif run.isascii() and run.isalnum():
            total += math.ceil(len(run) / 3)
        elif '\u0400' <= run[0] <= '\u052f':
            total += math.ceil(len(run) / 2)
        else:
            total += 1 if ord(run[0]) <= 0xffff else 2
    return total


def clip_tokens(text, limit, *, tail=False):
    if estimate_tokens(text) <= limit:
        return text
    low, high = 0, len(text)
    while low < high:
        mid = (low + high + 1) // 2
        candidate = text[-mid:] if tail else text[:mid]
        if estimate_tokens(candidate) <= limit:
            low = mid
        else:
            high = mid - 1
    start, end = (len(text) - low, len(text)) if tail else (0, low)
    # Never create a broken signed URL by cutting in the middle of its token.
    for match in re.finditer(r'https?://\S+|\[\[LINK_\d+\]\]', text):
        if match.start() < end < match.end():
            end = match.start()
        if match.start() < start < match.end():
            start = match.end()
    return text[start:end]


class ContextOverflow(Exception):
    def __init__(self, report):
        self.report = report
        super().__init__('Обязательные инструкции превышают бюджет контекста.')


def pack_context(parts, question, history=()):
    """Keep mandatory rules intact; shrink optional facts and oldest dialogue first.

    Parts are ordered by allocation priority. The final prompt contains one system
    message. Reports contain counts only, never customer messages or knowledge.
    """
    history = [h for h in list(history)[-6:] if h.get('role') in ('VISITOR', 'BOT', 'OWNER')]
    if history and history[-1]['role'] == 'VISITOR' and history[-1]['text'] == question:
        history.pop()
    framing = 3 + 6 * (2 + len(history)) + max(0, len(parts) - 1)
    limit = max(0, settings.AI_CONTEXT_SIZE - settings.AI_MAX_OUTPUT_TOKENS - SAFETY_TOKENS - framing)
    components = []
    for part in parts:
        components.append({**part, 'original_tokens': estimate_tokens(part['text']), 'tokens': 0})
    required = sum(c['original_tokens'] for c in components if c.get('required'))
    report = {'method': METHOD, 'model': settings.AI_CHAT_MODEL, 'context_size': settings.AI_CONTEXT_SIZE,
              'output_tokens': settings.AI_MAX_OUTPUT_TOKENS, 'safety_tokens': SAFETY_TOKENS,
              'framing_tokens': framing, 'input_limit': limit, 'components': [], 'overflow': False}
    if required + min(64, estimate_tokens(question)) > limit:
        report['overflow'] = True
        report['overflow_tokens'] = required + min(64, estimate_tokens(question)) - limit
        report['exceeded_components'] = [c['label'] for c in sorted(components, key=lambda c: -c['original_tokens'])
                                         if c.get('required') and c['original_tokens']]
        for c in components:
            c['tokens'] = c['original_tokens'] if c.get('required') else 0
        remaining = 0
        question_text = ''
    else:
        remaining = limit - required
        question_text = clip_tokens(question, min(remaining, max(64, limit // 3), 1024))
        remaining -= estimate_tokens(question_text)
        for c in components:
            if c.get('required'):
                c['tokens'] = c['original_tokens']
                continue
            c['text'] = clip_tokens(c['text'], min(remaining, c.get('cap', remaining)))
            c['tokens'] = estimate_tokens(c['text'])
            remaining -= c['tokens']
    turns = []
    for h in reversed(history):
        text = clip_tokens(h['text'], remaining, tail=True)
        if not text:
            break
        turns.insert(0, {'role': 'user' if h['role'] == 'VISITOR' else 'assistant', 'content': text})
        remaining -= estimate_tokens(text)
        if text != h['text']:
            break
    components += [dict(key='question', label='Сообщение клиента', text=question_text,
                        original_tokens=estimate_tokens(question), tokens=estimate_tokens(question_text)),
                   dict(key='history', label='История переписки', text='',
                        original_tokens=sum(estimate_tokens(h['text']) for h in history),
                        tokens=sum(estimate_tokens(h['content']) for h in turns))]
    report['components'] = [{k: c[k] for k in ('key', 'label', 'original_tokens', 'tokens')} |
                            {'trimmed': c['tokens'] < c['original_tokens']} for c in components]
    report['input_tokens'] = sum(c['tokens'] for c in components) + framing
    report['original_input_tokens'] = sum(c['original_tokens'] for c in components) + framing
    report['total_tokens'] = report['input_tokens'] + report['output_tokens'] + SAFETY_TOKENS
    report['trimmed'] = any(c['trimmed'] for c in report['components'])
    if report['overflow']:
        raise ContextOverflow(report)
    # Newline separators are already included in the conservative framing reserve.
    system = '\n'.join(c['text'] for c in components if c['key'] not in ('question', 'history') and c['tokens'])
    return [{'role': 'system', 'content': system}, *turns, {'role': 'user', 'content': question_text}], report


def report_key(workspace, card):
    return f'ai-context-v1:{workspace.pk}:{card.pk if card else "account"}'


def save_report(workspace, card, reports):
    try:
        caches['content'].set(report_key(workspace, card),
                              {'created_at': timezone.now().isoformat(), **reports}, 86400)
    except Exception:
        pass  # Disposable diagnostics must never prevent a chat reply.


def load_report(workspace, card):
    try:
        return caches['content'].get(report_key(workspace, card))
    except Exception:
        return None
