"""Production entry point; no URL/body access logging or secret-bearing tracebacks."""
import os

from core.logging import production_logging

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.production")
if os.environ["DJANGO_SETTINGS_MODULE"] != "config.production":
    raise RuntimeError("This server configuration requires config.production.")
bind = "0.0.0.0:" + os.getenv("PORT", "8000")
workers = int(os.getenv("WEB_CONCURRENCY", "2"))
worker_class = "sync"
timeout = 90
graceful_timeout = 30
accesslog = None
errorlog = "-"
logconfig_dict = production_logging()
