import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / 'db.sqlite3'
if DB.exists() or any(ROOT.glob('db.sqlite3-*')):
    raise SystemExit('Refusing to initialize: a database already exists. Use a clean extracted copy; no data was deleted.')
if not sys.stdin.isatty():
    raise SystemExit('Run in an interactive terminal to create the administrator securely.')
if input('Create a NEW local SQLite development database? Type CREATE: ').strip() != 'CREATE':
    raise SystemExit('Cancelled.')
env = os.environ.copy()
env['DJANGO_SETTINGS_MODULE'] = 'myproject.settings'

def manage(*args):
    subprocess.run([sys.executable, str(ROOT/'manage.py'), *args, '--settings=myproject.settings'], cwd=ROOT, env=env, check=True)

manage('check')
manage('migrate', '--noinput')
manage('create_dev_admin')
print('Fresh local development database initialized. No archived business records or media were imported.')
