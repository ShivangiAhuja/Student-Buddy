import asyncio
from datetime import timedelta
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from unittest.mock import patch
from uuid import uuid4

import httpx
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from groq import APIStatusError
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from conversations.models import Message
from problems.models import Problem
from .errors import ProviderError
from .models import ConversationLease, DailyUsage, MentorRequest
from .provider import Completion, generate


@override_settings(GROQ_API_KEY="test-only-provider-key")
class ProviderDeadlineTests(SimpleTestCase):
    def run_wire_fixture(self, slow=False):
        bodies = []
        payload = json.dumps({'id': 'test-completion', 'object': 'chat.completion', 'created': 0,
            'model': 'test-model', 'choices': [{'index': 0, 'finish_reason': 'stop', 'message': {
                'role': 'assistant', 'content': json.dumps({'response': 'Consider complements.', 'contains_full_solution': False})}}],
            'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}}).encode()
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                bodies.append(self.rfile.read(int(self.headers.get('Content-Length', 0))))
                rejected = not slow and len(bodies) == 1
                body = b'{"error":{"code":"json_validate_failed","message":"synthetic rejection"}}' if rejected else payload
                self.send_response(400 if rejected else 200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                try:
                    if slow:
                        self.wfile.write(body[:20]); self.wfile.flush()
                        time.sleep(1)
                        self.wfile.write(body[20:])
                    else:
                        self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        server.daemon_threads = True
        thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
        thread.start()
        from groq import AsyncGroq
        def sdk(**options):
            return AsyncGroq(base_url=f'http://127.0.0.1:{server.server_port}/v1',
                             http_client=httpx.AsyncClient(trust_env=False), **options)
        try:
            with patch('ai_engine.provider.Groq', side_effect=sdk):
                if slow:
                    start = time.monotonic()
                    with self.assertRaises(ProviderError) as caught:
                        generate([{'role': 'user', 'content': 'Synthetic hint request'}], budget_seconds=0.25)
                    self.assertEqual(caught.exception.code, 'provider_timeout')
                    self.assertLess(time.monotonic() - start, 0.9)
                    self.assertEqual(len(bodies), 1)
                else:
                    result = generate([{'role': 'user', 'content': 'Synthetic hint request'}], budget_seconds=2)
                    self.assertEqual(result.text, 'Consider complements.')
                    self.assertEqual(len(bodies), 2)
                    self.assertEqual(bodies[0], bodies[1])
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=1)

    def test_real_sdk_slow_response_body_obeys_total_deadline(self):
        self.run_wire_fixture(slow=True)

    def test_real_sdk_json_rejection_retries_the_same_payload(self):
        self.run_wire_fixture()

    def test_deadline_cancels_slow_provider_without_a_second_attempt(self):
        cancelled = []
        async def slow(**kwargs):
            try:
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                cancelled.append(True)
                raise
        with patch('ai_engine.provider.Groq') as sdk:
            create = sdk.return_value.__aenter__.return_value.chat.completions.create
            create.side_effect = slow
            start = time.monotonic()
            with self.assertRaises(ProviderError) as caught:
                generate([], budget_seconds=0.03)
            self.assertEqual(caught.exception.code, 'provider_timeout')
            self.assertLess(time.monotonic() - start, 0.8)
            self.assertEqual(create.await_count, 1)
            self.assertEqual(cancelled, [True])

    def test_json_retry_uses_remaining_budget_not_a_fresh_deadline(self):
        count = []
        request = httpx.Request('POST', 'https://provider.invalid')
        async def rejected_then_slow(**kwargs):
            count.append(kwargs['timeout'])
            if len(count) == 1:
                await asyncio.sleep(0.01)
                raise APIStatusError('test-only', response=httpx.Response(400, request=request),
                                     body={'code': 'json_validate_failed'})
            await asyncio.sleep(2)
        with patch('ai_engine.provider.Groq') as sdk:
            sdk.return_value.__aenter__.return_value.chat.completions.create.side_effect = rejected_then_slow
            start = time.monotonic()
            with self.assertRaises(ProviderError) as caught:
                generate([], budget_seconds=0.4)
            self.assertEqual(caught.exception.code, 'provider_timeout')
            self.assertEqual(len(count), 2)
            self.assertLess(count[1], count[0])
            self.assertLess(time.monotonic() - start, 1.2)

    def test_exhausted_budget_never_constructs_a_provider_client(self):
        with patch('ai_engine.provider.Groq') as sdk, self.assertRaises(ProviderError):
            generate([], budget_seconds=0)
        sdk.assert_not_called()


@override_settings(GROQ_API_KEY="test-only-provider-key", AI_GLOBAL_REQUEST_RATE=None)
class DurableCapacityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user('capacity-alice')
        cls.other = get_user_model().objects.create_user('capacity-bob')
        cls.problem = Problem.objects.create(title='Two Sum', url='https://leetcode.com/problems/two-sum/', statement='Find indices.')

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(self.user)}')
        self.provider = patch('ai_engine.services.provider.generate', return_value=Completion('Consider complements.')).start()
        self.addCleanup(patch.stopall)

    def payload(self, **changes):
        return {'request_id': str(uuid4()), 'problem_id': self.problem.pk, 'language': 'Python',
                'hint_level': 1, 'user_thought': 'Help me reason.', **changes}

    def post(self, payload):
        return self.client.post('/api/hints/', payload, format='json')

    @override_settings(AUTH_GLOBAL_REGISTER_RATE='1/hour')
    def test_global_registration_limit_cannot_be_reset_by_changing_ip(self):
        data = {'username': 'new-beta-user', 'email': 'beta@example.com',
                'password': 'Integration!User42-Maple', 'password_confirmation': 'Integration!User42-Maple'}
        first = APIClient().post('/api/auth/register/', data, format='json', REMOTE_ADDR='203.0.113.1')
        self.assertEqual(first.status_code, 201)
        data['username'] = 'second-beta-user'; data['email'] = 'second@example.com'
        second = APIClient().post('/api/auth/register/', data, format='json', REMOTE_ADDR='203.0.113.2')
        self.assertEqual(second.status_code, 429)

    @override_settings(AI_GLOBAL_DAILY_PROVIDER_CALL_LIMIT=2)
    def test_capacity_persists_across_accounts_cache_clear_and_conversation_deletion(self):
        data = self.payload()
        first = self.post(data)
        self.assertEqual(first.status_code, 200)
        cache.clear()
        self.assertEqual(self.post(data).status_code, 200)
        self.assertEqual(self.provider.call_count, 1)
        self.assertEqual(self.client.delete(f"/api/conversations/{first.data['conversation_id']}/").status_code, 204)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(self.other)}')
        denied = self.post(self.payload())
        self.assertEqual(denied.status_code, 429)
        self.assertEqual(denied.data['code'], 'global_quota_exceeded')
        self.assertEqual(MentorRequest.objects.count(), 1)
        self.assertFalse(DailyUsage.objects.filter(owner=self.other).exists())

    @override_settings(AI_GLOBAL_DAILY_PROVIDER_CALL_LIMIT=2)
    def test_failed_provider_attempts_still_consume_reserved_capacity(self):
        self.provider.side_effect = ProviderError('provider_timeout')
        self.assertEqual(self.post(self.payload()).status_code, 504)
        cache.clear()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {AccessToken.for_user(self.other)}')
        self.assertEqual(self.post(self.payload()).status_code, 429)
        self.assertEqual(self.provider.call_count, 1)
        self.assertFalse(Message.objects.exists())

    @override_settings(AI_GLOBAL_DAILY_PROVIDER_CALL_LIMIT=2)
    def test_capacity_resets_on_next_utc_day(self):
        self.assertEqual(self.post(self.payload()).status_code, 200)
        tomorrow = timezone.now() + timedelta(days=1)
        with patch('ai_engine.usage.timezone.now', return_value=tomorrow):
            self.assertEqual(self.post(self.payload()).status_code, 200)

    def test_late_result_is_not_saved_and_conversation_lease_is_released(self):
        clock = [0]
        def late(*args, **kwargs):
            self.assertLessEqual(kwargs['budget_seconds'], 21)
            clock[0] = 25
            return Completion('This result arrived too late.')
        self.provider.side_effect = late
        with patch('ai_engine.services.time.monotonic', side_effect=lambda: clock[0]):
            failed = self.post(self.payload())
        self.assertEqual(failed.status_code, 504)
        self.assertFalse(Message.objects.exists())
        self.assertFalse(ConversationLease.objects.exists())
        self.provider.side_effect = None
        data = self.payload(conversation_id=failed.data['conversation_id'])
        self.assertEqual(self.post(data).status_code, 200)
        self.assertEqual(Message.objects.count(), 2)
