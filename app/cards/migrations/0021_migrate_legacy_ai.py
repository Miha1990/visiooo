from django.db import migrations


def migrate_legacy(apps, schema_editor):
    Settings = apps.get_model('cards', 'CardChatSettings')
    Card = apps.get_model('cards', 'Card')
    Assistant = apps.get_model('cards', 'CardAssistant')
    Knowledge = apps.get_model('cards', 'AIKnowledge')
    Control = apps.get_model('cards', 'AIRequestControl')
    Control.objects.using(schema_editor.connection.alias).get_or_create(pk=1)
    for record in Settings.objects.using(schema_editor.connection.alias).all().iterator():
        ai = record.config.get('ai', {})
        if not ai.get('enabled'):
            continue
        for card in Card.objects.using(schema_editor.connection.alias).filter(
                workspace_id=record.workspace_id, template__isnull=True).exclude(status='deleted').iterator():
            config = {
                'enabled': True, 'mode': 'auto', 'name': record.config['title'], 'business': ai.get('prompt', '')[:4000],
                'role': 'Консультант', 'objective': 'Помочь посетителю выбрать следующий шаг.',
                'goal': 'consultation', 'custom_goal': '', 'language': 'Русский',
                'address': 'вы', 'style': 'Доброжелательный и краткий', 'max_length': 600,
                'welcome': record.config['welcome'], 'no_answer': record.config['fallback'],
                'unavailable': record.config['fallback'],
            }
            Assistant.objects.using(schema_editor.connection.alias).get_or_create(card_id=card.pk, defaults={'config': config})
            prompt = ai.get('prompt', '').strip()
            for offset in range(0, len(prompt), 4000):
                Knowledge.objects.using(schema_editor.connection.alias).create(card_id=card.pk,
                    kind='company', title=f'Прежняя инструкция ИИ ({offset // 4000 + 1})', content=prompt[offset:offset+4000])


class Migration(migrations.Migration):
    dependencies = [('cards', '0020_ai_assistant')]
    operations = [migrations.RunPython(migrate_legacy, migrations.RunPython.noop)]
