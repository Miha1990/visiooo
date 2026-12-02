"""Move the optional chat to accounts, preserving old configurations and history."""
from collections import defaultdict
from copy import deepcopy
import unicodedata
import uuid
from django.db import migrations, models
import django.db.models.deletion


def normalize(value):
    result = []
    for char in unicodedata.normalize('NFKC', value).lower().replace('ё', 'е'):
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


def migrate_chat(apps, schema_editor):
    alias = schema_editor.connection.alias
    Card = apps.get_model('cards', 'Card')
    Workspace = apps.get_model('workspaces', 'Workspace')
    Settings = apps.get_model('cards', 'CardChatSettings')
    Thread = apps.get_model('cards', 'CardChatThread')
    Message = apps.get_model('cards', 'CardChatMessage')
    Image = apps.get_model('cards', 'CardChatImage')
    enabled = Card.objects.using(alias).filter(chat_enabled=True).values_list('workspace_id',flat=True)
    Workspace.objects.using(alias).filter(pk__in=enabled).update(chat_enabled=True)

    configs = defaultdict(list)
    for record in Settings.objects.using(alias).select_related('card').order_by('pk'):
        configs[record.card.workspace_id].append(record)
    for workspace_id, records in configs.items():
        primary = max(records,key=lambda r:(r.card.chat_enabled, r.config.get('enabled',True), r.pk))
        config = deepcopy(primary.config)
        rules, words, ids = [], set(), set()
        for record in [primary, *(r for r in records if r.pk != primary.pk)]:
            for rule in record.config.get('rules',[]):
                triggers = [word for word in rule['triggers'] if normalize(word) not in words]
                if not triggers or len(rules) >= 100:
                    continue
                rule = deepcopy(rule)
                rule['triggers'] = triggers
                if rule['id'] in ids:
                    rule['id'] = str(uuid.uuid5(uuid.NAMESPACE_URL,f'visiooo-chat:{record.pk}:{rule["id"]}'))
                ids.add(rule['id'])
                words.update(normalize(word) for word in triggers)
                rules.append(rule)
        config['rules'] = rules
        # Original versions remain downloadable if several card bots were combined.
        archive = [{'cardId':str(r.card_id),'cardName':r.card.draft.get('name',''),
                    'config':r.config,'version':r.version} for r in records] if len(records) > 1 else []
        Settings.objects.using(alias).filter(pk=primary.pk).update(
            workspace_id=workspace_id, config=config, version=primary.version+1, legacy_configs=archive)
        Settings.objects.using(alias).filter(pk__in=[r.pk for r in records if r.pk != primary.pk]).delete()

    for image in Image.objects.using(alias).select_related('card').iterator():
        Image.objects.using(alias).filter(pk=image.pk).update(workspace_id=image.card.workspace_id)

    groups = defaultdict(list)
    for thread in Thread.objects.using(alias).select_related('card').order_by('created_at','pk'):
        groups[(thread.card.workspace_id,thread.visitor_hash)].append(thread)
    for (workspace_id, _), threads in groups.items():
        canonical = threads[0]
        Thread.objects.using(alias).filter(pk=canonical.pk).update(workspace_id=workspace_id)
        if len(threads) == 1:
            continue
        messages, request_ids = [], set()
        maximum = max(t.last_seq for t in threads)
        for thread in threads:
            for message in Message.objects.using(alias).filter(thread_id=thread.pk).order_by('seq'):
                messages.append((message,message.seq <= thread.owner_read,message.seq <= thread.visitor_read))
                key = (message.role,message.request_id)
                if message.request_id and key in request_ids:
                    message.request_id = uuid.uuid5(uuid.NAMESPACE_URL,f'visiooo-chat-message:{message.pk}')
                request_ids.add((message.role,message.request_id))
                # Put moved records above all old sequences before chronological ordering.
                maximum += 1
                Message.objects.using(alias).filter(pk=message.pk).update(
                    thread_id=canonical.pk,seq=maximum,request_id=message.request_id)
        messages.sort(key=lambda item:(item[0].created_at,str(item[0].id)))
        owner_read = visitor_read = len(messages)
        for seq, (message, seen_by_owner, seen_by_visitor) in enumerate(messages,1):
            Message.objects.using(alias).filter(pk=message.pk).update(seq=seq)
            if message.role == 'VISITOR' and not seen_by_owner:
                owner_read = min(owner_read,seq-1)
            if message.role == 'OWNER' and not seen_by_visitor:
                visitor_read = min(visitor_read,seq-1)
        statuses = {t.status for t in threads}
        status = 'ACTIVE' if 'ACTIVE' in statuses else 'WAITING' if 'WAITING' in statuses else 'CLOSED' if statuses == {'CLOSED'} else 'BOT'
        newest = max(threads,key=lambda t:t.updated_at)
        name = next((t.visitor_name for t in sorted(threads,key=lambda t:t.updated_at,reverse=True) if t.visitor_name),'')
        Thread.objects.using(alias).filter(pk=canonical.pk).update(
            card_id=newest.card_id,visitor_name=name,status=status,escalated=any(t.escalated for t in threads),
            last_seq=len(messages),owner_read=owner_read,visitor_read=visitor_read,updated_at=newest.updated_at)
        Thread.objects.using(alias).filter(pk__in=[t.pk for t in threads[1:]]).delete()


class Migration(migrations.Migration):
    dependencies = [('cards','0016_card_chat_enabled_cardchatimage_cardchatsettings_and_more'),
                    ('workspaces','0003_account_chat_access')]
    operations = [
        migrations.AddField(model_name='cardchatsettings',name='workspace',field=models.ForeignKey(
            to='workspaces.workspace',on_delete=django.db.models.deletion.CASCADE,null=True)),
        migrations.AddField(model_name='cardchatsettings',name='legacy_configs',field=models.JSONField(default=list,blank=True)),
        migrations.AddField(model_name='cardchatthread',name='workspace',field=models.ForeignKey(
            to='workspaces.workspace',on_delete=django.db.models.deletion.CASCADE,null=True,related_name='chat_threads')),
        migrations.AddField(model_name='cardchatimage',name='workspace',field=models.ForeignKey(
            to='workspaces.workspace',on_delete=django.db.models.deletion.CASCADE,null=True,related_name='chat_images')),
        migrations.RemoveConstraint(model_name='cardchatthread',name='unique_card_chat_visitor'),
        migrations.RunPython(migrate_chat),
        migrations.RemoveIndex(model_name='cardchatthread',name='chat_card_status_idx'),
        migrations.AlterField(model_name='cardchatthread',name='card',field=models.ForeignKey(
            to='cards.card',on_delete=django.db.models.deletion.SET_NULL,null=True,blank=True,related_name='chat_threads')),
        migrations.RemoveField(model_name='cardchatsettings',name='card'),
        migrations.RemoveField(model_name='cardchatimage',name='card'),
        migrations.AlterField(model_name='cardchatsettings',name='workspace',field=models.OneToOneField(
            to='workspaces.workspace',on_delete=django.db.models.deletion.CASCADE,related_name='chat_settings')),
        migrations.AlterField(model_name='cardchatthread',name='workspace',field=models.ForeignKey(
            to='workspaces.workspace',on_delete=django.db.models.deletion.CASCADE,related_name='chat_threads')),
        migrations.AlterField(model_name='cardchatimage',name='workspace',field=models.ForeignKey(
            to='workspaces.workspace',on_delete=django.db.models.deletion.CASCADE,related_name='chat_images')),
        migrations.AddConstraint(model_name='cardchatthread',constraint=models.UniqueConstraint(
            fields=['workspace','visitor_hash'],name='unique_account_chat_visitor')),
        migrations.AddIndex(model_name='cardchatthread',index=models.Index(
            fields=['workspace','status','-updated_at'],name='chat_account_status_idx')),
        migrations.RemoveField(model_name='card',name='chat_enabled'),
    ]
