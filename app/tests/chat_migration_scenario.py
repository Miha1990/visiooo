"""Run the real account-chat migration against an isolated, throwaway database."""
import os
from pathlib import Path
import uuid

os.environ['DEBUG'] = 'true'
os.environ['DATABASE_URL'] = ''
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.conf import settings
settings.DATABASES['default']['NAME'] = os.environ['CHAT_MIGRATION_DB']
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


def run():
    old_target = [('cards','0016_card_chat_enabled_cardchatimage_cardchatsettings_and_more'),
                  ('workspaces','0003_account_chat_access')]
    executor = MigrationExecutor(connection)
    executor.migrate(old_target)
    apps = executor.loader.project_state(old_target).apps
    User = apps.get_model('accounts','User')
    Workspace = apps.get_model('workspaces','Workspace')
    Card = apps.get_model('cards','Card')
    Settings = apps.get_model('cards','CardChatSettings')
    Thread = apps.get_model('cards','CardChatThread')
    Message = apps.get_model('cards','CardChatMessage')
    Image = apps.get_model('cards','CardChatImage')
    user = User.objects.create(email='migration@example.test')
    workspace = Workspace.objects.create(owner_id=user.pk)
    other_user = User.objects.create(email='other-migration@example.test')
    other_workspace = Workspace.objects.create(owner_id=other_user.pk)
    one = Card.objects.create(workspace_id=workspace.pk,chat_enabled=True)
    two = Card.objects.create(workspace_id=workspace.pk,chat_enabled=False)
    other_card = Card.objects.create(workspace_id=other_workspace.pk)
    first_config = {'enabled':True,'title':'First','welcome':'Hello','fallback':'Ask owner','rules':[
        {'id':'same-id','enabled':True,'triggers':['delivery'],'answer':'First answer'}]}
    second_config = {'enabled':True,'title':'Second','welcome':'Hi','fallback':'Unknown','rules':[
        {'id':'same-id','enabled':True,'triggers':['DELIVERY!','returns'],'answer':'Second answer'}]}
    Settings.objects.create(card_id=one.pk,config=first_config,version=4)
    Settings.objects.create(card_id=two.pk,config=second_config,version=9)
    original_image = Image.objects.create(card_id=two.pk,image=b'original image',bytes=14)
    same_key = uuid.uuid4()
    first = Thread.objects.create(card_id=one.pk,visitor_hash='same-visitor',status='WAITING',
                                  escalated=True,last_seq=2,visitor_name='First name')
    second = Thread.objects.create(card_id=two.pk,visitor_hash='same-visitor',status='ACTIVE',
                                   escalated=True,last_seq=2,owner_read=1,visitor_name='Latest name')
    untouched = Thread.objects.create(card_id=other_card.pk,visitor_hash='same-visitor',status='BOT',last_seq=1)
    Message.objects.create(thread_id=first.pk,seq=1,role='VISITOR',text='First question',request_id=same_key)
    Message.objects.create(thread_id=first.pk,seq=2,role='BOT',text='Forwarded to owner')
    Message.objects.create(thread_id=second.pk,seq=1,role='VISITOR',text='Second question',request_id=same_key)
    Message.objects.create(thread_id=second.pk,seq=2,role='OWNER',text='Personal answer',request_id=uuid.uuid4())
    Message.objects.create(thread_id=untouched.pk,seq=1,role='VISITOR',text='Other account')
    original_ids = set(Message.objects.values_list('pk',flat=True))
    executor = MigrationExecutor(connection)
    targets = executor.loader.graph.leaf_nodes()
    executor.migrate(targets)
    apps = executor.loader.project_state(targets).apps
    Workspace = apps.get_model('workspaces','Workspace')
    Settings = apps.get_model('cards','CardChatSettings')
    Thread = apps.get_model('cards','CardChatThread')
    Message = apps.get_model('cards','CardChatMessage')
    Image = apps.get_model('cards','CardChatImage')
    assert Workspace.objects.get(pk=workspace.pk).chat_enabled
    assert not Workspace.objects.get(pk=other_workspace.pk).chat_enabled
    assert Settings.objects.count() == 1
    config = Settings.objects.get(workspace_id=workspace.pk)
    assert config.config['title'] == 'First'
    assert len(config.legacy_configs) == 2
    assert config.legacy_configs[0]['config'] == first_config
    assert config.legacy_configs[1]['config'] == second_config
    assert config.config['rules'][1]['triggers'] == ['returns']
    assert config.config['rules'][0]['id'] != config.config['rules'][1]['id']
    assert config.version == 5
    assert set(Message.objects.values_list('pk',flat=True)) == original_ids
    assert Thread.objects.filter(workspace_id=workspace.pk).count() == 1
    merged = Thread.objects.get(workspace_id=workspace.pk)
    assert merged.status == 'ACTIVE'
    assert merged.handoff_notified
    assert not Thread.objects.get(pk=untouched.pk).handoff_notified
    assert merged.visitor_name == 'Latest name'
    assert merged.last_seq == 4
    assert merged.owner_read == 0
    assert merged.visitor_read == 3
    assert list(Message.objects.filter(thread_id=merged.pk).values_list('seq',flat=True)) == [1,2,3,4]
    assert len(set(Message.objects.filter(thread_id=merged.pk,role='VISITOR').values_list('request_id',flat=True))) == 2
    assert Thread.objects.get(pk=untouched.pk).workspace_id == other_workspace.pk
    assert Image.objects.get(pk=original_image.pk).workspace_id == workspace.pk
    assert bytes(Image.objects.get(pk=original_image.pk).image) == b'original image'
    Card = apps.get_model('cards','Card')
    Card.objects.filter(workspace_id=workspace.pk).delete()
    assert Thread.objects.get(pk=merged.pk).card_id is None
    assert Message.objects.count() == 5
    assert Image.objects.filter(pk=original_image.pk).exists()
    print('Account chat migration: settings, archives, messages, identities and images preserved.')


if __name__ == '__main__':
    run()
