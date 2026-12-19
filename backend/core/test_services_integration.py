"""Opt-in real-service tests. Default SQLite runs must report these as skipped."""
from concurrent.futures import ThreadPoolExecutor
import os
import subprocess
import sys
from unittest import skipUnless
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.conf import settings
from django.db import connection, close_old_connections
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient

from conversations.models import Conversation, Message
from conversations.services import append_message
from problems.models import Problem
from ai_engine.services import reserve
from ai_engine.errors import MentorError
from ai_engine.models import MentorRequest

ENABLED = os.getenv('STUDENT_BUDDY_INTEGRATION_SERVICES') == '1'


@skipUnless(ENABLED, 'Real PostgreSQL integration requires the isolated Docker profile.')
class PostgreSQLIntegrationTests(TransactionTestCase):
    def setUp(self):
        self.assertEqual(settings.SETTINGS_MODULE, 'config.integration')
        self.assertEqual(connection.vendor, 'postgresql')
        self.assertEqual(connection.settings_dict['NAME'], 'test_buddy_integration')
        self.user = get_user_model().objects.create_user('integration-owner')
        self.problem = Problem.objects.create(title='Two Sum', url='https://leetcode.com/problems/two-sum/', statement='Find two indices.')
        self.conversation = Conversation.objects.create(owner=self.user, problem=self.problem, language='Python')

    def test_concurrent_message_writers_preserve_unique_chronological_sequence(self):
        def write(index):
            close_old_connections()
            try:
                return append_message(conversation_id=self.conversation.pk, owner=self.user,
                                      role='user', content=f'Disposable thought {index}').sequence
            finally:
                connection.close()
        with ThreadPoolExecutor(max_workers=4) as pool:
            sequences = list(pool.map(write, range(4)))
        self.assertEqual(sorted(sequences), [1, 2, 3, 4])
        self.assertEqual(list(Message.objects.values_list('sequence', flat=True)), [1, 2, 3, 4])

    @override_settings(AI_GLOBAL_DAILY_PROVIDER_CALL_LIMIT=2)
    def test_postgres_global_capacity_serializes_concurrent_accounts(self):
        users = [get_user_model().objects.create_user(f'quota-owner-{i}') for i in range(4)]
        def attempt(user):
            close_old_connections()
            try:
                reserve(user, {'request_id': uuid4(), 'problem_id': self.problem.pk, 'language': 'Python',
                               'hint_level': 1, 'user_thought': 'Disposable test', 'code': ''})
                return 'accepted'
            except MentorError as error:
                return str(error.detail['code'])
            finally:
                connection.close()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(attempt, users))
        self.assertEqual(results.count('accepted'), 1)
        self.assertEqual(results.count('global_quota_exceeded'), 3)
        self.assertEqual(MentorRequest.objects.count(), 1)

    def test_database_connection_failure_and_healthy_connection_recovery(self):
        from django.db.backends.postgresql.base import DatabaseWrapper
        broken_settings = dict(connection.settings_dict)
        broken_settings.update({'HOST': '127.0.0.1', 'PORT': 1, 'OPTIONS': {'connect_timeout': 1}})
        broken = DatabaseWrapper(broken_settings, alias='disposable-unreachable')
        try:
            with patch('core.views.connection', broken):
                response = APIClient().get('/api/ready/')
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json(), {'status': 'unavailable'})
        finally:
            broken.close()
        self.assertEqual(APIClient().get('/api/ready/').status_code, 200)


@skipUnless(ENABLED, 'Real Redis integration requires the isolated Docker profile.')
class RedisIntegrationTests(SimpleTestCase):
    def setUp(self):
        self.assertEqual(settings.SETTINGS_MODULE, 'config.integration')
        self.assertEqual(settings.CACHES['default']['LOCATION'], 'redis://redis:6379/1')
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_two_application_processes_share_the_same_rate_counter(self):
        script = """import django; django.setup()
from django.conf import settings
from core.throttles import GlobalAIThrottle
settings.AI_GLOBAL_REQUEST_RATE='1/minute'
print(GlobalAIThrottle().allow_request(object(),object()))
"""
        results = [subprocess.run([sys.executable, '-B', '-c', script], capture_output=True, text=True, timeout=20) for _ in range(2)]
        for result in results:
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([result.stdout.strip() for result in results], ['True', 'False'])

    def test_redis_counter_operations_support_concurrent_workers(self):
        cache.set('disposable-counter', 0, 30)
        with ThreadPoolExecutor(max_workers=8) as pool:
            values = list(pool.map(lambda _: cache.incr('disposable-counter'), range(8)))
        self.assertEqual(sorted(values), list(range(1, 9)))
