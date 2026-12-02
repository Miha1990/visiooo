from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('workspaces', '0002_alter_membership_options_alter_workspace_options_and_more')]
    operations = [
        migrations.AddField(model_name='workspace', name='chat_enabled', field=models.BooleanField(
            default=False, verbose_name='Подключён чат аккаунта',
            help_text='Отдельная дополнительная опция для всех визиток аккаунта. Пока подключается администратором для тестирования.')),
        migrations.AddField(model_name='workspace', name='chat_access_until', field=models.DateTimeField(
            null=True, blank=True, verbose_name='Чат доступен до',
            help_text='Пусто — тестовый доступ без срока. Позже срок может продлеваться отдельной оплатой чата.')),
    ]
