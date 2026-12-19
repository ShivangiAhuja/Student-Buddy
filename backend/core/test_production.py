"""Configuration checks use synthetic environment values, never private .env data."""
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError
from django.test import SimpleTestCase, override_settings
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.test import APIClient

from config.database import postgres_from_url
from core.logging import SafeEventFormatter
from core.throttles import GlobalAIThrottle, SafeScopedRateThrottle, LimiterUnavailable


PRODUCTION_ENV = {
    "DJANGO_SETTINGS_MODULE": "config.production", "DJANGO_LOAD_DOTENV": "false",
    "DJANGO_DEBUG": "false", "DJANGO_SECRET_KEY": "phase-7b-test-only-django-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789abcdefghij",
    "JWT_SIGNING_KEY": "phase-7b-test-only-jwt-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789abcdefghij",
    "GROQ_API_KEY": "test-only-provider-credential", "DJANGO_ALLOWED_HOSTS": "buddy.example.com",
    "DATABASE_URL": "postgresql://test_user:test_password@database.example.com/test_database",
    "REDIS_URL": "redis://cache.example.com:6379/0", "DJANGO_TRUST_RENDER_PROXY": "true",
    "DJANGO_HTTPS_VERIFIED": "true", "DJANGO_HSTS_SECONDS": "3600",
}


class ProductionSettingsTests(SimpleTestCase):
    def run_settings(self, changes=None, script=None):
        env = {key: value for key, value in os.environ.items()
               if key in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP"}}
        env.update(PRODUCTION_ENV)
        env.update(changes or {})
        script = script or "from django.conf import settings; print(settings.DEBUG)"
        return subprocess.run([sys.executable, "-B", "-c", script], env=env,
                              cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=30)

    def test_verified_https_production_has_only_intentional_hsts_scope_warnings(self):
        result = self.run_settings(script="import django; django.setup(); from django.core.management import call_command; call_command('check', deploy=True, fail_level='ERROR')")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("security.W005", result.stderr)
        self.assertIn("security.W021", result.stderr)
        self.assertIn("2 issues", result.stderr)

    def test_trusted_proxy_https_redirect_host_validation_and_public_probe(self):
        result = self.run_settings(script="""
import json, django
django.setup()
from rest_framework.test import APIClient
c=APIClient(HTTP_HOST='buddy.example.com')
redirect=c.get('/api/auth/profile/')
secure=c.get('/api/auth/profile/',HTTP_X_FORWARDED_PROTO='https')
health=c.get('/api/health/')
bad_host=c.get('/api/health/',HTTP_HOST='attacker.example.com')
print(json.dumps({'redirect':redirect.status_code,'secure':secure.status_code,'health':health.status_code,
'bad_host':bad_host.status_code,'hsts':secure.get('Strict-Transport-Security')}))
""")
        self.assertEqual(result.returncode, 0, result.stderr)
        # Privacy-safe logging can precede the fixed summary.
        result = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertEqual(result, {"redirect": 301, "secure": 401, "health": 200,
                                  "bad_host": 400, "hsts": "max-age=3600"})

    def test_production_security_database_and_cache_configuration(self):
        result = self.run_settings(script="""
import json
from django.conf import settings as s
print(json.dumps({'debug':s.DEBUG,'ssl':s.SECURE_SSL_REDIRECT,'cookies':s.SESSION_COOKIE_SECURE and s.CSRF_COOKIE_SECURE,
'hsts':s.SECURE_HSTS_SECONDS,'preload':s.SECURE_HSTS_PRELOAD,'subdomains':s.SECURE_HSTS_INCLUDE_SUBDOMAINS,
'hosts':s.ALLOWED_HOSTS,'proxy':s.SECURE_PROXY_SSL_HEADER,'proxies':s.REST_FRAMEWORK['NUM_PROXIES'],
'cache':s.CACHES['default']['BACKEND'],'db':s.DATABASES['default']['ENGINE'],'csrf':s.CSRF_TRUSTED_ORIGINS}))
""")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertFalse(data["debug"])
        self.assertTrue(data["ssl"] and data["cookies"])
        self.assertEqual(data["hsts"], 3600)
        self.assertFalse(data["preload"] or data["subdomains"])
        self.assertEqual(data["hosts"], ["buddy.example.com"])
        self.assertEqual(data["proxy"], ["HTTP_X_FORWARDED_PROTO", "https"])
        self.assertEqual(data["proxies"], 1)
        self.assertIn("redis", data["cache"])
        self.assertIn("postgresql", data["db"])
        self.assertEqual(data["csrf"], [])

    def test_invalid_production_configuration_fails_closed(self):
        for changes in [{"DJANGO_DEBUG": "true"}, {"DJANGO_ALLOWED_HOSTS": "*"},
                        {"DJANGO_ALLOWED_HOSTS": ".example.com"}, {"DJANGO_ALLOWED_HOSTS": "https://buddy.example.com"},
                        {"DATABASE_URL": "", "DB_ENGINE": "sqlite"}, {"REDIS_URL": ""},
                        {"REDIS_URL": "http://cache.example.com"}, {"DJANGO_TRUST_RENDER_PROXY": "false"},
                        {"DJANGO_CSRF_TRUSTED_ORIGINS": "https://*.example.com"},
                        {"DJANGO_CSRF_TRUSTED_ORIGINS": "https://buddy.example.com:invalid"},
                        {"DJANGO_HTTPS_VERIFIED": "false"}, {"DJANGO_HSTS_SECONDS": "-1"},
                        {"AI_GLOBAL_REQUEST_RATE": "0/minute"}]:
            with self.subTest(setting=list(changes)):
                result = self.run_settings(changes)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("ImproperlyConfigured", result.stderr)

    def test_deadline_budget_and_integration_settings_reject_unsafe_configuration(self):
        for changes in [{'AI_REQUEST_DEADLINE_SECONDS': '25'}, {'AI_GLOBAL_DAILY_PROVIDER_CALL_LIMIT': '0'},
                        {'AI_GLOBAL_DAILY_PROVIDER_CALL_LIMIT': '1'}, {'AUTH_GLOBAL_REGISTER_RATE': '0/hour'},
                        {'STUDENT_BUDDY_INTEGRATION_SERVICES': '1'},
                        {'DJANGO_SETTINGS_MODULE': 'config.integration', 'STUDENT_BUDDY_INTEGRATION_SERVICES': '1'}]:
            result = self.run_settings(changes)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('ImproperlyConfigured', result.stderr)

    def test_hsts_is_not_enabled_before_https_verification(self):
        result = self.run_settings({"DJANGO_HTTPS_VERIFIED": "false", "DJANGO_HSTS_SECONDS": "0"},
                                   "from django.conf import settings; print(settings.SECURE_HSTS_SECONDS)")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "0")

    def test_production_does_not_read_dotenv_even_if_requested(self):
        result = self.run_settings({"DJANGO_LOAD_DOTENV": "true"}, """
from unittest.mock import patch
with patch('dotenv.load_dotenv', side_effect=AssertionError('Private dotenv must not be loaded')):
    from django.conf import settings
    assert settings.DEBUG is False
""")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_database_url_parses_encoded_credentials_and_redacts_invalid_values(self):
        database = postgres_from_url("postgresql://test_user:encoded%40test@database.example.com:5433/buddy?sslmode=verify-full")
        self.assertEqual(database["PASSWORD"], "encoded@test")
        self.assertEqual(database["PORT"], 5433)
        self.assertEqual(database["OPTIONS"]["sslmode"], "verify-full")
        for url in ["postgresql://user:test-password@host:bad/db", "postgresql://user:test-password@host/db?sslmode=disable",
                    "sqlite:///private-db", "postgresql://user:test-password@host/db?unexpected=secret"]:
            with self.subTest(), self.assertRaises(ImproperlyConfigured) as caught:
                postgres_from_url(url)
            self.assertNotIn("test-password", str(caught.exception))


class OperationalSafetyTests(SimpleTestCase):
    def tearDown(self):
        cache.clear()

    def test_production_log_formatter_never_renders_messages_urls_or_tracebacks(self):
        record = logging.LogRecord("django.request", logging.ERROR, __file__, 1,
                                   "Authorization: %s /api?token=private-test-token", ("private-test-token",),
                                   (ValueError, ValueError("private-test-token"), None))
        record.status_code = 500
        result = SafeEventFormatter().format(record)
        self.assertNotIn("private-test-token", result)
        self.assertNotIn("Authorization", result)
        self.assertEqual(json.loads(result)["status"], 500)
        self.assertEqual(json.loads(result)["exception_type"], "ValueError")

    @override_settings(AI_GLOBAL_REQUEST_RATE="1/minute")
    def test_global_rate_is_shared_between_different_callers(self):
        cache.clear()
        limiter = GlobalAIThrottle()
        self.assertTrue(limiter.allow_request(object(), object()))
        self.assertFalse(GlobalAIThrottle().allow_request(object(), object()))

    @override_settings(AI_GLOBAL_REQUEST_RATE="1/minute")
    def test_redis_limiter_failures_are_sanitized_and_fail_closed(self):
        for limiter in [GlobalAIThrottle(), SafeScopedRateThrottle()]:
            view = type("View", (), {"throttle_scope": "ai"})()
            request = type("Request", (), {"user": type("User", (), {"is_authenticated": True, "pk": 1})()})()
            with self.subTest(limiter=type(limiter).__name__), patch.object(limiter.cache, "get", side_effect=RedisConnectionError("private-test-token")):
                with self.assertRaises(LimiterUnavailable) as caught:
                    limiter.allow_request(request, view)
                self.assertEqual(caught.exception.status_code, 503)
                self.assertNotIn("private-test-token", str(caught.exception))

    def test_readiness_checks_dependencies_and_sanitizes_outages(self):
        for error in [None, DatabaseError("private-test-token"), RedisConnectionError("private-test-token")]:
            with self.subTest(error=type(error).__name__), patch("core.views.connection") as connection, patch("core.views.cache") as cache_mock:
                if isinstance(error, DatabaseError):
                    connection.cursor.side_effect = error
                elif error:
                    cache_mock.get.side_effect = error
                response = APIClient().get("/api/ready/")
                self.assertEqual(response.status_code, 503 if error else 200)
                self.assertNotIn(b"private-test-token", response.content)
                self.assertEqual(response["Cache-Control"], "no-store")

    @override_settings(API_MAX_BODY_BYTES=100)
    def test_authentication_json_body_is_bounded_too(self):
        response = APIClient().post('/api/auth/login/', {"username": "x" * 101, "password": "test"}, format='json')
        self.assertEqual(response.status_code, 413)
