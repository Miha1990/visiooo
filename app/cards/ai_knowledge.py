"""Forms, account-scoped review and lossless JSON interchange for the existing KB."""
import json
from difflib import SequenceMatcher

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import MaxLengthValidator

from .ai_models import AIKnowledge
from .chatbot import normalize_trigger
from .models import Card

MAX_APPROVED = 300
MAX_PENDING = 600
JSON_LIMIT = 8 * 1024 * 1024
EDIT_FIELDS = ['kind', 'category', 'title', 'question', 'alternatives', 'content', 'keywords',
               'keyword_mode', 'priority', 'source', 'valid_on', 'visibility', 'link_policy',
               'contact_policy', 'is_paid_material', 'material_policy', 'scope_all', 'assigned_cards']


class LinesField(forms.CharField):
    widget = forms.Textarea

    def __init__(self, *args, item_limit=200, **kwargs):
        self.item_limit = item_limit
        super().__init__(*args, required=False, max_length=2200, **kwargs)
        self.widget.attrs['rows'] = 3

    def prepare_value(self, value):
        return '\n'.join(value) if isinstance(value, list) else value

    def clean(self, value):
        text = super().clean(value)
        items = list(dict.fromkeys(line.strip() for line in text.splitlines() if line.strip()))
        if len(items) > 10 or any(len(item) > self.item_limit for item in items):
            raise ValidationError(f'До 10 строк, каждая до {self.item_limit} символов.')
        return items


class KnowledgeForm(forms.ModelForm):
    alternatives = LinesField(label='Альтернативные формулировки (по одной в строке)')
    keywords = LinesField(label='Кодовые слова (по одному в строке)', item_limit=80)
    entry_enabled = forms.BooleanField(label='Использовать после утверждения', required=False, initial=True)
    priority = forms.IntegerField(label='Приоритет', min_value=1, max_value=100, initial=50)

    class Meta:
        model = AIKnowledge
        fields = EDIT_FIELDS
        labels = dict(kind='Тип записи', category='Категория', title='Название', question='Основной вопрос',
                      content='Утверждённый ответ', keyword_mode='Условия кодового слова', source='Источник информации',
                      valid_on='Дата актуальности', visibility='Доступность информации', link_policy='Выдача ссылок',
                      contact_policy='Выдача контактов', is_paid_material='Содержит платные материалы',
                      material_policy='Выдача платных материалов', scope_all='Все визитки аккаунта',
                      assigned_cards='Выбранные визитки (одна или несколько)')
        widgets = {'content': forms.Textarea(attrs={'rows': 5, 'maxlength': 4000}),
                   'valid_on': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}

    def __init__(self, *args, workspace, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['assigned_cards'].queryset = Card.objects.filter(workspace=workspace, template__isnull=True).exclude(status='deleted')
        if self.instance.pk and not self.is_bound:
            self.initial['entry_enabled'] = self.instance.publish_enabled if self.instance.status == 'pending' else self.instance.enabled
        if self.is_bound and not self.data.get('knowledge_v2'):
            # Compatibility with the previously deployed title/content form and API clients.
            self.data = self.data.copy()
            for name in EDIT_FIELDS:
                if name in ('kind', 'title', 'content', 'assigned_cards'):
                    continue
                value = self.initial.get(name, self.fields[name].initial)
                if name in ('alternatives', 'keywords'):
                    value = '\n'.join(value or [])
                self.data[name] = value if value is not None else ''
        self.fields['content'].max_length = 4000
        self.fields['content'].validators.append(MaxLengthValidator(4000))

    def clean(self):
        data = super().clean()
        if not data.get('scope_all') and not data.get('assigned_cards'):
            self.add_error('assigned_cards', 'Выберите визитки или разрешите все визитки аккаунта.')
        if data.get('kind') == 'keyword' and not data.get('keywords'):
            self.add_error('keywords', 'Укажите хотя бы одно кодовое слово.')
        return data

    def save(self, commit=True):
        entry = super().save(commit=False)
        entry.publish_enabled = self.cleaned_data['entry_enabled']
        entry.enabled = entry.publish_enabled if entry.status == 'approved' else False
        if not entry.question and entry.kind == 'faq':
            entry.question = entry.title
        if commit:
            entry.save()
            self.save_m2m()
        return entry


def reset_index(entry):
    entry.version += 1
    entry.embedding, entry.embedding_model, entry.indexed_at = [], '', None
    entry.index_error, entry.retry_index_at = '', None


class DuplicateIndex:
    def __init__(self, workspace):
        self.rows = []
        for entry in AIKnowledge.objects.filter(workspace=workspace).exclude(status='rejected').order_by('status', '-priority'):
            self.add(entry)

    def add(self, entry):
        question = normalize_trigger(entry.question or entry.title)
        self.rows.append((entry, question, set(question.split()), normalize_trigger(entry.content),
                          {normalize_trigger(value) for value in entry.alternatives}))

    def find(self, entry):
        question, answer = normalize_trigger(entry.question or entry.title), normalize_trigger(entry.content)
        words = set(question.split())
        best, rank = None, 0
        for candidate, cq, cw, ca, aliases in self.rows:
            if candidate.pk == entry.pk:
                continue
            score = 1 if question and (question == cq or question in aliases) or answer and answer == ca else 0
            if not score and len(words & cw) / max(len(words), len(cw), 1) >= .5:
                score = SequenceMatcher(None, question, cq, autojunk=False).ratio()
            if score >= .88 and score > rank:
                best, rank = candidate, score
                if rank == 1:
                    break
        return best


def mark_duplicate(entry, index=None):
    entry.duplicate_of = (index or DuplicateIndex(entry.workspace)).find(entry)
    if entry.duplicate_of and normalize_trigger(entry.content) != normalize_trigger(entry.duplicate_of.content):
        entry.analysis = dict(entry.analysis)
        warning = 'В базе есть похожий вопрос с другим ответом. Проверьте цены, условия и актуальность перед подтверждением.'
        entry.analysis['conflicts'] = list(dict.fromkeys(entry.analysis.get('conflicts', []) + [warning]))


def entry_json(entry):
    data = {field: getattr(entry, field) for field in EDIT_FIELDS if field not in ('assigned_cards', 'valid_on')}
    data.update(enabled=entry.publish_enabled if entry.status == 'pending' else entry.enabled, valid_on=entry.valid_on.isoformat() if entry.valid_on else None,
                assigned_cards=[str(pk) for pk in entry.assigned_cards.values_list('pk', flat=True)],
                status=entry.status, embedding=entry.embedding, embedding_model=entry.embedding_model,
                usage_count=entry.usage_count, updated_at=entry.updated_at.isoformat(),
                evidence=entry.evidence, analysis=entry.analysis)
    return data


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Повторяющийся ключ JSON')
        result[key] = value
    return result


def import_forms(upload, workspace):
    if upload is None or upload.size > JSON_LIMIT:
        raise ValidationError('Выберите JSON-файл размером до 8 МБ.')
    try:
        raw = json.loads(upload.read(JSON_LIMIT + 1).decode('utf-8-sig'), object_pairs_hook=_object,
                         parse_constant=lambda value: (_ for _ in ()).throw(ValueError('Число JSON')))
    except (ValueError, UnicodeError, RecursionError):
        raise ValidationError('Некорректный JSON UTF-8. Повторяющиеся ключи и нечисловые значения запрещены.')
    if isinstance(raw, dict):
        if raw.get('schema_version', 1) != 1:
            raise ValidationError('Неподдерживаемая версия формата JSON.')
        raw = raw.get('entries')
    if not isinstance(raw, list) or not 1 <= len(raw) <= 300:
        raise ValidationError('Ожидается список от 1 до 300 записей или объект с полем entries.')
    forms_out = []
    for i, row in enumerate(raw, 1):
        if not isinstance(row, dict):
            raise ValidationError(f'Запись {i}: ожидается объект.')
        string_fields = ('kind', 'category', 'title', 'question', 'content', 'answer', 'approved_answer', 'keyword_mode',
                         'source', 'visibility', 'link_policy', 'contact_policy', 'material_policy')
        if any(key in row and not isinstance(row[key], str) for key in string_fields):
            raise ValidationError(f'Запись {i}: текстовые поля должны содержать строки.')
        if 'priority' in row and type(row['priority']) is not int:
            raise ValidationError(f'Запись {i}: priority должен быть целым числом.')
        if row.get('valid_on') is not None and not isinstance(row['valid_on'], str):
            raise ValidationError(f'Запись {i}: valid_on должен быть датой YYYY-MM-DD или null.')
        data = {'knowledge_v2': '1', 'kind': 'faq', 'scope_all': True, 'priority': 50,
                'visibility': 'public', 'link_policy': 'allow', 'contact_policy': 'allow',
                'material_policy': 'direct', **{k: v for k, v in row.items() if k in EDIT_FIELDS}}
        data['content'] = row.get('content', row.get('answer', row.get('approved_answer', '')))
        data['title'] = row.get('title', row.get('question', ''))
        for field in ('alternatives', 'keywords'):
            values = row.get(field, [])
            if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
                raise ValidationError(f'Запись {i}: {field} должен быть списком строк.')
            data[field] = '\n'.join(values)
        for field in ('scope_all', 'is_paid_material', 'enabled'):
            if field in row and type(row[field]) is not bool:
                raise ValidationError(f'Запись {i}: {field} должен быть true или false.')
        if not isinstance(data.get('assigned_cards', []), list):
            raise ValidationError(f'Запись {i}: assigned_cards должен быть списком UUID.')
        data['keyword_mode'] = row.get('keyword_mode', 'exact')
        data['entry_enabled'] = row.get('enabled', True)
        data['valid_on'] = data.get('valid_on') or ''
        data['source'] = data.get('source') or f'JSON: {upload.name}'[:500]
        form = KnowledgeForm(data, workspace=workspace)
        if not form.is_valid():
            raise ValidationError(f'Запись {i}: ' + '; '.join(f'{key}: {", ".join(errors)}' for key, errors in form.errors.items()))
        forms_out.append(form)
    return forms_out
