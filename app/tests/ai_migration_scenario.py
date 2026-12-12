"""Exercise the data migration on a disposable DB, never the developer's data."""
import os
os.environ['DEBUG'] = 'true'
os.environ['DATABASE_URL'] = ''
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django
django.setup()
from django.conf import settings
settings.DATABASES['default']['NAME'] = os.environ['CHAT_MIGRATION_DB']
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

executor = MigrationExecutor(connection)
target = [('cards', '0019_chat_message_lookup_index')]
executor.migrate(target)
apps = executor.loader.project_state(target).apps
User = apps.get_model('accounts', 'User')
Workspace = apps.get_model('workspaces', 'Workspace')
Card = apps.get_model('cards', 'Card')
Chat = apps.get_model('cards', 'CardChatSettings')
Thread = apps.get_model('cards', 'CardChatThread')
Message = apps.get_model('cards', 'CardChatMessage')
owner = User.objects.create(email='legacy-ai@example.test')
workspace = Workspace.objects.create(owner_id=owner.pk)
one = Card.objects.create(workspace_id=workspace.pk)
two = Card.objects.create(workspace_id=workspace.pk)
other_owner = User.objects.create(email='other-ai@example.test')
other = Workspace.objects.create(owner_id=other_owner.pk)
other_card = Card.objects.create(workspace_id=other.pk)
empty_owner = User.objects.create(email='connected-chat@example.test')
empty_workspace = Workspace.objects.create(owner_id=empty_owner.pk, chat_enabled=True)
original = {'enabled': True, 'title': 'Помощник', 'welcome': 'Привет', 'fallback': 'Владельцу',
            'rules': [], 'ai': {'enabled': True, 'prompt': 'з' * 6000}}
Chat.objects.create(workspace_id=workspace.pk, config=original)
thread = Thread.objects.create(workspace_id=workspace.pk, card_id=one.pk, visitor_hash='test', last_seq=1)
message = Message.objects.create(thread_id=thread.pk, seq=1, role='VISITOR', text='Сохранить сообщение')
executor = MigrationExecutor(connection)
legacy_target = [('cards', '0021_migrate_legacy_ai')]
executor.migrate(legacy_target)
legacy_apps = executor.loader.project_state(legacy_target).apps
LegacyAssistant = legacy_apps.get_model('cards', 'CardAssistant')
from datetime import timedelta
from django.utils import timezone
latest_config = LegacyAssistant.objects.get(card_id=two.pk).config
latest_config['role'] = 'Последний активный консультант'
LegacyAssistant.objects.filter(card_id=two.pk).update(config=latest_config, version=7,
    updated_at=timezone.now() + timedelta(seconds=1))
pending = legacy_apps.get_model('cards', 'AIJob').objects.create(
    card_id=one.pk, message_id=message.pk, config_version=1)
knowledge_ids = set(legacy_apps.get_model('cards', 'AIKnowledge').objects.values_list('pk', flat=True))
preserved = legacy_apps.get_model('cards', 'AIKnowledge').objects.first()
preserved.kind, preserved.enabled = 'faq', False
preserved.embedding, preserved.embedding_model = [.25, .5], 'legacy-vector'
preserved.indexed_at = timezone.now()
preserved.save()
executor = MigrationExecutor(connection)
targets = executor.loader.graph.leaf_nodes()
executor.migrate(targets)
apps = executor.loader.project_state(targets).apps
Assistant = apps.get_model('cards', 'CardAssistant')
Knowledge = apps.get_model('cards', 'AIKnowledge')
Message = apps.get_model('cards', 'CardChatMessage')
Chat = apps.get_model('cards', 'CardChatSettings')
assert Assistant.objects.count() == 2
assert not Assistant.objects.filter(card_id=other_card.pk).exists()
assert Knowledge.objects.count() == 4
for card in (one, two):
    assert Assistant.objects.get(card_id=card.pk).config['mode'] == 'auto'
    assert sum(len(e.content) for e in Knowledge.objects.filter(card_id=card.pk)) == 6000
assert Message.objects.get(pk=message.pk).text == 'Сохранить сообщение'
assert Message.objects.get(pk=message.pk).source_card_id is None
assert Chat.objects.get(workspace_id=workspace.pk).config == original
Account = apps.get_model('cards', 'AccountAssistant')
account = Account.objects.get(workspace_id=workspace.pk)
assert account.config['enabled']
assert account.config['mode'] == 'auto'
assert account.config['role'] == 'Последний активный консультант'
assert account.version == 8
assert len(account.legacy_configs) == 2
assert not Account.objects.filter(workspace_id=other.pk).exists()
assert Knowledge.objects.filter(workspace_id=workspace.pk).count() == 4
assert not Knowledge.objects.filter(workspace_id=other.pk).exists()
assert set(Knowledge.objects.values_list('pk', flat=True)) == knowledge_ids
retained = Knowledge.objects.get(pk=preserved.pk)
assert retained.content == preserved.content
assert retained.question == retained.title
assert retained.status == 'approved' and retained.scope_all
assert retained.enabled is False
assert retained.embedding == [.25, .5] and retained.embedding_model == 'legacy-vector'
assert retained.indexed_at == preserved.indexed_at
assert retained.usage_count == 0
assert Account.objects.get(workspace_id=empty_workspace.pk).config['mode'] == 'off'
job = apps.get_model('cards', 'AIJob').objects.get(pk=pending.pk)
assert job.workspace_id == workspace.pk
assert job.status == 'cancelled'
assert apps.get_model('cards', 'CardChatThread').objects.get(pk=thread.pk).status == 'WAITING'
assert Message.objects.filter(thread_id=thread.pk).count() == 2
apps.get_model('cards', 'Card').objects.filter(pk=one.pk).delete()
assert Knowledge.objects.filter(workspace_id=workspace.pk).count() == 4
assert Knowledge.objects.filter(workspace_id=workspace.pk, card__isnull=True).count() == 2
assert Account.objects.get(pk=account.pk).config == account.config
print('Legacy AI migration verified')
