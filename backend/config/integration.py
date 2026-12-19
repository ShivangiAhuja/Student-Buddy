"""Disposable Docker test profile. Never use for a hosted/user-data environment."""
import os
from django.core.exceptions import ImproperlyConfigured

if os.getenv('STUDENT_BUDDY_INTEGRATION_SERVICES') != '1' or os.getenv('DJANGO_LOAD_DOTENV') != 'false':
    raise ImproperlyConfigured('Integration settings require the explicit disposable-test environment.')

from .settings import *  # noqa: F403,E402
from core.logging import production_logging

if (DATABASES['default']['ENGINE'] != 'django.db.backends.postgresql'
        or DATABASES['default']['NAME'] != 'buddy_integration'
        or DATABASES['default']['HOST'] != 'postgres'):
    raise ImproperlyConfigured('Integration tests may use only the dedicated Docker test database.')
DATABASES['default']['TEST'] = {'NAME': 'test_buddy_integration'}
CACHES = {'default': {
    'BACKEND': 'django.core.cache.backends.redis.RedisCache',
    'LOCATION': 'redis://redis:6379/1', 'KEY_PREFIX': 'student-buddy-integration',
    'OPTIONS': {'socket_connect_timeout': 1, 'socket_timeout': 1},
}}
LOGGING = production_logging()
