"""Small privacy-first operational events: never format arbitrary messages/tracebacks."""
import json
import logging
from datetime import datetime, timezone


class SafeEventFormatter(logging.Formatter):
    def format(self, record):
        event = {"time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(), "level": record.levelname,
                 "event": "error" if record.levelno >= logging.ERROR else "event"}
        status = getattr(record, "status_code", None)
        if type(status) is int and 100 <= status <= 599:
            event["status"] = status
        if record.exc_info and record.exc_info[0]:
            event["exception_type"] = record.exc_info[0].__name__
        return json.dumps(event)


def production_logging():
    return {
        "version": 1, "disable_existing_loggers": False,
        "formatters": {"safe": {"()": "core.logging.SafeEventFormatter"}},
        "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "safe", "stream": "ext://sys.stdout"}},
        "root": {"handlers": ["console"], "level": "INFO"},
        "loggers": {
            name: {"handlers": ["console"], "level": level, "propagate": False}
            for name, level in {"django": "INFO", "django.server": "INFO", "httpx": "WARNING",
                                "groq": "WARNING", "django.db.backends": "WARNING",
                                "gunicorn.error": "INFO", "gunicorn.access": "WARNING"}.items()
        },
    }
