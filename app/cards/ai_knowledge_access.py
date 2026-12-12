"""Client-visible knowledge. Closed content is excluded before any provider call."""
import copy
import re

from django.db.models import Q

from .ai_models import AIKnowledge, AccountAssistant
from .chatbot import normalize_trigger


def keyword_matches(entry, question):
    text = normalize_trigger(question)
    for word in entry.keywords:
        value = normalize_trigger(word)
        if value and (value == text or entry.keyword_mode == 'phrase' and f' {value} ' in f' {text} '):
            return True
    return False


def direct_match(entry, question):
    text = normalize_trigger(question)
    return bool(text and (text in {normalize_trigger(value) for value in [entry.question or entry.title, *entry.alternatives]}
                         or entry.kind == 'keyword' and keyword_matches(entry, question)))


def client_entries(workspace, question, card=None):
    entries = AIKnowledge.objects.filter(workspace=workspace, enabled=True, status='approved',
                                        visibility__in=['public', 'direct'])
    entries = entries.filter(Q(scope_all=True) | Q(assigned_cards=card)) if card is not None else entries.filter(scope_all=True)
    words = set(normalize_trigger(question).split())
    asks_link = bool(words & {'ссылка', 'ссылку', 'ссылки', 'сайт', 'сайта', 'url', 'link'})
    asks_contact = bool(words & {'контакты', 'контакт', 'телефон', 'номер', 'почта', 'email', 'адрес', 'связаться'})
    asks_material = bool(words & {'материал', 'материалы', 'скачать', 'доступ', 'файл', 'урок', 'лекция', 'лекцию'})
    result = []
    for entry in entries.distinct():
        direct = direct_match(entry, question)
        if entry.visibility == 'direct' and not direct:
            continue
        if entry.is_paid_material and (entry.material_policy == 'deny' or entry.material_policy == 'direct' and not (direct and asks_material)):
            continue
        entry = copy.copy(entry)
        def scrub(value):
            if entry.link_policy == 'deny' or entry.link_policy == 'direct' and not asks_link:
                value = re.sub(r'(?:https?://|www\.)[^\s<>]+', '[ссылка скрыта]', value, flags=re.I)
            if entry.contact_policy == 'deny' or entry.contact_policy == 'direct' and not asks_contact:
                value = re.sub(r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|(?<!\w)\+?\d[\d ()-]{8,}\d', '[контакт скрыт]', value)
            return value
        entry.title, entry.question, entry.content = map(scrub, (entry.title, entry.question, entry.content))
        entry.alternatives = [scrub(v) for v in entry.alternatives]
        result.append(entry)
    return result


def restricted_history(workspace):
    if AccountAssistant.objects.filter(workspace=workspace, protect_history=True).exists():
        return True
    return AIKnowledge.objects.filter(workspace=workspace, status='approved').filter(
        Q(scope_all=False) | ~Q(visibility='public') | ~Q(link_policy='allow') |
        ~Q(contact_policy='allow') | Q(is_paid_material=True)).exists()
