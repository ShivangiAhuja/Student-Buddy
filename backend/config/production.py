"""Render production profile. Supply secrets in the hosting environment only."""
import os
import re
from urllib.parse import urlsplit

from .settings import *  # noqa: F403
from core.logging import production_logging

if os.getenv("STUDENT_BUDDY_INTEGRATION_SERVICES") == "1":
    raise ImproperlyConfigured("Disposable integration tests must not use production settings.")

if DEBUG:
    raise ImproperlyConfigured("Production requires DJANGO_DEBUG=false.")
DEBUG = False
if len(SECRET_KEY) < 50 or SECRET_KEY.startswith("django-insecure-"):
    raise ImproperlyConfigured("Production requires a random Django secret of at least 50 characters.")
if not GROQ_API_KEY or GROQ_API_KEY.startswith(("replace-", "your-")):
    raise ImproperlyConfigured("Configure the provider credential in the hosting secret settings.")

hostnames = os.getenv("DJANGO_ALLOWED_HOSTS", "").strip() or os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
ALLOWED_HOSTS = [host.strip().lower() for host in hostnames.split(",") if host.strip()]
if not ALLOWED_HOSTS or any(len(host) > 253 or any(
        not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in host.split(".")) for host in ALLOWED_HOSTS):
    raise ImproperlyConfigured("Production requires exact hostnames without schemes, ports or wildcards.")

if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Production requires PostgreSQL; SQLite is for local development only.")
database = DATABASES["default"]
if (any(not database.get(key) for key in ("NAME", "USER", "PASSWORD", "HOST"))
        or database.get("OPTIONS", {}).get("sslmode") not in {"require", "verify-ca", "verify-full"}):
    raise ImproperlyConfigured("Configure PostgreSQL credentials and a TLS-enabled SSL mode.")

redis_url = os.getenv("REDIS_URL", "").strip()
try:
    redis = urlsplit(redis_url)
    if redis.scheme not in {"redis", "rediss"} or not redis.hostname or redis.fragment or redis.query:
        raise ValueError
    redis.port
except ValueError:
    raise ImproperlyConfigured("Production requires a valid shared REDIS_URL.") from None
CACHES = {"default": {
    "BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": redis_url,
    "KEY_PREFIX": "student-buddy", "TIMEOUT": 300,
    "OPTIONS": {"socket_connect_timeout": 1, "socket_timeout": 1},
}}

SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
USE_X_FORWARDED_HOST = False
if not env_bool("DJANGO_TRUST_RENDER_PROXY", False):
    raise ImproperlyConfigured("Confirm trusted Render ingress with DJANGO_TRUST_RENDER_PROXY=true.")
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# These public probes contain no user data and must work for internal HTTP probes.
SECURE_REDIRECT_EXEMPT = [r"^api/health/$", r"^api/ready/$"]
REST_FRAMEWORK = {**REST_FRAMEWORK, "NUM_PROXIES": env_positive_int("DJANGO_TRUSTED_PROXY_COUNT", 1)}

CSRF_TRUSTED_ORIGINS = [origin.strip() for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if origin.strip()]
for origin in CSRF_TRUSTED_ORIGINS:
    try:
        parsed = urlsplit(origin)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                or parsed.path or parsed.query or parsed.fragment or "*" in origin or parsed.port not in {None, 443}):
            raise ValueError
    except ValueError:
        raise ImproperlyConfigured("CSRF trusted origins must be exact HTTPS origins.") from None

try:
    SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_HSTS_SECONDS", "0"))
    if not 0 <= SECURE_HSTS_SECONDS <= 31536000:
        raise ValueError
except ValueError:
    raise ImproperlyConfigured("DJANGO_HSTS_SECONDS must be between 0 and 31536000.") from None
if SECURE_HSTS_SECONDS and not env_bool("DJANGO_HTTPS_VERIFIED", False):
    raise ImproperlyConfigured("Verify HTTPS before enabling HSTS with DJANGO_HTTPS_VERIFIED=true.")
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False

AI_GLOBAL_REQUEST_RATE = os.getenv("AI_GLOBAL_REQUEST_RATE", "60/minute").strip()
if not re.fullmatch(r"[1-9][0-9]*/(?:second|minute|hour|day)", AI_GLOBAL_REQUEST_RATE):
    raise ImproperlyConfigured("Configure a positive AI_GLOBAL_REQUEST_RATE such as 60/minute.")
AUTH_GLOBAL_REGISTER_RATE = os.getenv("AUTH_GLOBAL_REGISTER_RATE", "20/hour").strip()
if not re.fullmatch(r"[1-9][0-9]*/(?:second|minute|hour|day)", AUTH_GLOBAL_REGISTER_RATE):
    raise ImproperlyConfigured("Configure a positive AUTH_GLOBAL_REGISTER_RATE such as 20/hour.")
AI_GLOBAL_DAILY_PROVIDER_CALL_LIMIT = env_positive_int("AI_GLOBAL_DAILY_PROVIDER_CALL_LIMIT", 200)
if AI_GLOBAL_DAILY_PROVIDER_CALL_LIMIT < 2:
    raise ImproperlyConfigured("Reserve capacity for at least two provider attempts.")
# Bound DB lock/statement stalls too; these are not a transaction-wide stopwatch.
DATABASES["default"]["OPTIONS"]["options"] = "-c statement_timeout=3000 -c lock_timeout=2000"
STATIC_ROOT = BASE_DIR / "staticfiles"
LOGGING = production_logging()
