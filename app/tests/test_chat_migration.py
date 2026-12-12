import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from django.test import SimpleTestCase


class AccountChatMigrationTests(SimpleTestCase):
    def test_existing_ollama_instructions_move_to_isolated_card_knowledge(self):
        app = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as folder:
            env = {**os.environ,'DEBUG':'true','DATABASE_URL':'','PYTHONIOENCODING':'utf-8',
                   'CHAT_MIGRATION_DB':str(Path(folder)/'migration.sqlite3'),'PYTHONPATH':str(app)}
            completed = subprocess.run([sys.executable,str(app/'tests/ai_migration_scenario.py')],
                cwd=app.parent,env=env,capture_output=True,text=True,encoding='utf-8',timeout=90)
            self.assertEqual(completed.returncode,0,completed.stdout+completed.stderr)

    def test_existing_card_chat_data_moves_to_accounts_without_loss(self):
        app = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as folder:
            env = {**os.environ,'DEBUG':'true','DATABASE_URL':'','PYTHONIOENCODING':'utf-8',
                   'CHAT_MIGRATION_DB':str(Path(folder)/'migration.sqlite3'),'PYTHONPATH':str(app)}
            completed = subprocess.run([sys.executable,str(app/'tests/chat_migration_scenario.py')],
                cwd=app.parent,env=env,capture_output=True,text=True,encoding='utf-8',timeout=90)
            self.assertEqual(completed.returncode,0,completed.stdout+completed.stderr)
