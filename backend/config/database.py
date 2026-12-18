"""Parse a provider-supplied PostgreSQL URL without echoing credentials on failure."""
import os
from urllib.parse import parse_qs, unquote, urlsplit

from django.core.exceptions import ImproperlyConfigured


def postgres_from_url(value):
    try:
        if not isinstance(value, str) or any(c.isspace() for c in value) or "\\" in value:
            raise ValueError
        url = urlsplit(value)
        query = parse_qs(url.query, strict_parsing=True) if url.query else {}
        if (url.scheme not in {"postgres", "postgresql"} or not url.hostname
                or not url.username or not url.password or url.fragment
                or not url.path.strip("/") or set(query) - {"sslmode"}
                or any(len(values) != 1 for values in query.values())):
            raise ValueError
        sslmode = query.get("sslmode", [os.getenv("DB_SSLMODE", "require")])[0]
        if sslmode not in {"require", "verify-ca", "verify-full"}:
            raise ValueError
        options = {"sslmode": sslmode, "connect_timeout": 3}
        if os.getenv("DB_SSLROOTCERT"):
            options["sslrootcert"] = os.environ["DB_SSLROOTCERT"]
        return {
            "ENGINE": "django.db.backends.postgresql", "NAME": unquote(url.path[1:]),
            "USER": unquote(url.username), "PASSWORD": unquote(url.password),
            "HOST": url.hostname, "PORT": url.port or 5432, "OPTIONS": options,
            "CONN_MAX_AGE": 60, "CONN_HEALTH_CHECKS": True,
        }
    except (TypeError, ValueError):
        raise ImproperlyConfigured("DATABASE_URL must be a valid TLS-enabled PostgreSQL URL.") from None
