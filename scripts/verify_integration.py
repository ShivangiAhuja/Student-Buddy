"""Opt-in local Docker verification. Synthetic fixtures only; no private env files."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request
import urllib.error
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
BASE = ['docker', 'compose', '--env-file', 'integration/compose.env', '--project-name',
        'student-buddy-7c', '-f', 'compose.integration.yaml']


def compose(args, label, timeout=300):
    result = subprocess.run(BASE + args, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'{label} failed (exit {result.returncode}); run the documented command to inspect disposable-test output.')
    print('PASS:', label, flush=True)
    return result.stdout.strip()


def request(path, data=None, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = urllib.request.Request('http://127.0.0.1:18080' + path,
                                 data=json.dumps(data).encode() if data is not None else None, headers=headers)
    # No redirects/proxies or external endpoints are needed for this local fixture.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=5) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read(65536))


def wait_ready(expected):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            if request('/api/ready/')[0] == expected:
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.25)
    raise RuntimeError('Readiness did not reach the expected state.')


def main():
    if not shutil.which('docker'):
        print('BLOCKED: Docker is not installed/on PATH. Real PostgreSQL, Redis and Linux verification was not executed.')
        return 2
    info = subprocess.run(['docker', 'info', '--format', '{{.ServerVersion}}'], capture_output=True, timeout=20)
    if info.returncode:
        print('BLOCKED: Docker daemon is unavailable. No real-service results are claimed.')
        return 2
    compose(['build'], 'Linux dependency/image build', timeout=900)
    compose(['up', '-d', 'postgres', 'redis'], 'isolated PostgreSQL/Redis startup')
    compose(['run', '--rm', 'app', 'python', '-B', 'manage.py', 'migrate', '--noinput'], 'PostgreSQL migrations')
    compose(['run', '--rm', 'app', 'python', '-B', 'manage.py', 'migrate', '--check'], 'PostgreSQL migration consistency')
    compose(['run', '--rm', 'app', 'python', '-B', 'manage.py', 'test', '--noinput'],
            'full backend suite plus opt-in PostgreSQL/Redis/concurrency tests')
    compose(['run', '--rm', 'app', 'node', '--test', '/app/tests/extension.test.cjs',
             '/app/tests/extension-integration.test.cjs', '/app/tests/production-build.test.cjs'], 'Linux extension tests')
    compose(['run', '--rm', 'app', 'python', '-B', '/app/scripts/integration_seed.py'], 'disposable Django/usage fixture seed')
    compose(['--profile', 'server', 'up', '-d', 'server'], 'two-worker Gunicorn startup')
    wait_ready(200)
    server_container = compose(['ps', '-a', '-q', 'server'], 'server process lookup')
    processes = subprocess.run(['docker', 'top', server_container, '-eo', 'comm'], capture_output=True, text=True, timeout=10)
    if processes.returncode or len(processes.stdout.strip().splitlines()) < 4:
        raise RuntimeError('Expected a Gunicorn master and two worker processes.')
    if request('/api/health/')[0] != 200:
        raise RuntimeError('Liveness check failed.')
    print('PASS: liveness/readiness without private dotenv', flush=True)
    credentials = {'username': 'integration-demo', 'password': 'Integration!Only42-Maple'}
    first = request('/api/auth/login/', credentials)
    second = request('/api/auth/login/', credentials)
    denied = request('/api/auth/login/', credentials)
    if [first[0], second[0], denied[0]] != [200, 200, 429]:
        raise RuntimeError('Shared authentication rate-limit verification failed.')
    token = first[1]['access']
    if request('/api/auth/profile/', token=token)[0] != 200:
        raise RuntimeError('Authenticated profile failed.')
    print('PASS: HTTP authentication and shared two-worker limits', flush=True)
    compose(['stop', 'redis'], 'Redis outage injection')
    wait_ready(503)
    status, error = request('/api/auth/login/', credentials)
    if status != 503 or error.get('code') != 'limiter_unavailable':
        raise RuntimeError('Redis outage did not fail closed.')
    compose(['start', 'redis'], 'Redis restart')
    wait_ready(200)
    if request('/api/auth/login/', credentials)[0] != 429:
        raise RuntimeError('Redis restart lost the active authentication rate limit.')
    print('PASS: Redis outage/recovery and persistent rate state', flush=True)
    compose(['stop', 'postgres'], 'PostgreSQL outage injection')
    wait_ready(503)
    compose(['start', 'postgres'], 'PostgreSQL restart')
    wait_ready(200)
    if request('/api/auth/profile/', token=token)[0] != 200:
        raise RuntimeError('Database restart recovery failed.')
    print('PASS: database outage/recovery', flush=True)
    suffix = uuid4().hex[:12]
    backup = '/tmp/buddy-' + suffix + '.dump'
    restored = 'buddy_restore_' + suffix
    compose(['exec', '-T', 'postgres', 'pg_dump', '-U', 'buddy', '--format=custom',
             '--file=' + backup, 'buddy_integration'], 'disposable PostgreSQL backup')
    compose(['exec', '-T', 'postgres', 'createdb', '-U', 'buddy', restored], 'empty restore target')
    compose(['exec', '-T', 'postgres', 'pg_restore', '-U', 'buddy', '--exit-on-error', '--no-owner',
             '--dbname=' + restored, backup], 'PostgreSQL restore')
    for table in ['auth_user', 'problems_problem', 'conversations_conversation', 'conversations_message',
                  'ai_engine_mentorrequest', 'ai_engine_dailyusage']:
        sql = 'SELECT COUNT(*) FROM ' + table
        original = compose(['exec', '-T', 'postgres', 'psql', '-U', 'buddy', '-d', 'buddy_integration', '-tAc', sql], 'source fixture count')
        restored_count = compose(['exec', '-T', 'postgres', 'psql', '-U', 'buddy', '-d', restored, '-tAc', sql], 'restored fixture count')
        if original != restored_count:
            raise RuntimeError('Restored application table counts differ.')
    print('PASS: auth/conversation/message/usage backup and restore', flush=True)
    compose(['kill', '-s', 'SIGTERM', 'server'], 'Gunicorn SIGTERM')
    container = compose(['ps', '-a', '-q', 'server'], 'Gunicorn container lookup')
    code = subprocess.run(['docker', 'wait', container], capture_output=True, text=True, timeout=20)
    if code.returncode or code.stdout.strip() != '0':
        raise RuntimeError('Gunicorn did not shut down cleanly.')
    print('PASS: Linux Gunicorn graceful shutdown', flush=True)
    compose(['stop'], 'stop disposable services (volumes retained)')
    print('Integration verification completed. Only disposable Docker data was used; production TLS and real Groq were not tested.')
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (RuntimeError, subprocess.TimeoutExpired, OSError, ValueError, KeyError):
        print('FAILED: disposable integration verification did not finish. No deployment readiness is claimed; inspect the documented test commands.')
        raise SystemExit(1)
