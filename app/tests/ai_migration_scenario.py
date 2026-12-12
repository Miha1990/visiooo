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
original = {'enabled': True, 'title': 'Помощник', 'welcome': 'Привет', 'fallback': 'Владельцу',
            'rules': [], 'ai': {'enabled': True, 'prompt': 'з' * 6000}}
Chat.objects.create(workspace_id=workspace.pk, config=original)
thread = Thread.objects.create(workspace_id=workspace.pk, card_id=one.pk, visitor_hash='test', last_seq=1)
message = Message.objects.create(thread_id=thread.pk, seq=1, role='VISITOR', text='Сохранить сообщение')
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
print('Legacy AI migration verified')
