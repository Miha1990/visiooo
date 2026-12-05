import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


BASH = str(Path('C:/Program Files/Git/bin/bash.exe')) if os.name == 'nt' else shutil.which('bash')


@unittest.skipUnless(BASH and Path(BASH).exists(), 'Bash is required')
class DeploymentTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ['ops', 'app', 'bin']:
            (self.root / name).mkdir()
        shutil.copyfile(Path(__file__).parents[1] / 'deploy.sh', self.root / 'ops/deploy.sh')
        (self.root / 'ops/release_smoke.py').write_text('# test fixture\n')
        (self.root / 'app/.env').write_text('TEST_ENV=true\n')
        self.script('git', '''case "$*" in
  "status --porcelain --untracked-files=no") exit 0;;
  "rev-parse HEAD") echo test-revision;;
  "pull --ff-only origin main") exit 0;;
  *) exit 20;;
esac
''')
        self.script('docker', '''echo "$*" >> "$DEPLOY_CALLS"
case "$*" in
  *pg_dump*) echo fake-dump;;
  *"pg_restore --list"*) cat >/dev/null; test "${FAIL_BACKUP:-false}" != true;;
  *"pg_restore --file=/dev/null"*) cat >/dev/null; test "${FAIL_BACKUP_DATA:-false}" != true;;
  *"exec -T web python - "*) cat >/dev/null; test "${FAIL_SMOKE:-false}" != true;;
esac
''')

    def script(self, name, body):
        path = self.root / 'bin' / name
        path.write_text('#!/usr/bin/env bash\nset -euo pipefail\n' + body, newline='\n')
        path.chmod(0o755)

    def deploy(self, **flags):
        init = self.root / 'bash-env'
        init.write_text('export PATH="$DEPLOY_BIN:$PATH"\n', newline='\n')
        bin_path = (self.root / 'bin').as_posix()
        if os.name == 'nt':
            bin_path = '/' + bin_path[0].lower() + bin_path[2:]
        env = {**os.environ, 'PATH': str(self.root / 'bin') + os.pathsep + os.environ['PATH'],
               'BASH_ENV': init.as_posix(), 'DEPLOY_BIN': bin_path,
               'DEPLOY_CALLS': (self.root / 'calls.log').as_posix(), **flags}
        result = subprocess.run([BASH, 'ops/deploy.sh'], cwd=self.root, env=env, capture_output=True, text=True, encoding='utf-8', timeout=30)
        calls = self.root / 'calls.log'
        return result, calls.read_text() if calls.exists() else ''

    def test_verified_backup_precedes_migrations_and_http_check_precedes_success(self):
        result, calls = self.deploy()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLess(calls.index('pg_restore --list'), calls.index('manage.py migrate'))
        self.assertLess(calls.index('pg_restore --file=/dev/null'), calls.index('manage.py migrate'))
        self.assertLess(calls.index('exec -T web python - '), calls.index('cleanup_unused_assets'))
        self.assertIn('Обновление завершено', result.stdout)
        dump = next((self.root / 'backups').glob('*.dump'))
        self.assertIn(dump.name, Path(str(dump) + '.sha256').read_text())
        self.assertEqual(Path(str(dump) + '.revision').read_text().strip(), 'test-revision')

    def test_invalid_backup_stops_before_migrations(self):
        result, calls = self.deploy(FAIL_BACKUP='true')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('manage.py migrate', calls)
        self.assertNotIn('Обновление завершено', result.stdout)

    def test_failed_http_check_never_reports_success_or_starts_cleanup(self):
        result, calls = self.deploy(FAIL_SMOKE='true')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('cleanup_unused_assets', calls)
        self.assertNotIn('Обновление завершено', result.stdout)

    def test_unreadable_data_with_valid_archive_catalog_stops_before_migrations(self):
        result, calls = self.deploy(FAIL_BACKUP_DATA='true')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('pg_restore --list', calls)
        self.assertNotIn('manage.py migrate', calls)
