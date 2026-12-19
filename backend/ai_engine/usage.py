from django.conf import settings
from datetime import timedelta
from django.db.models import F
from django.db import connection
from django.utils import timezone

from .errors import MentorError
from .models import DailyUsage, MentorRequest


MAX_PROVIDER_ATTEMPTS = 2


def reserve_global_capacity():
    """Called inside reserve's transaction, before its MentorRequest insert.

    Retained request rows are a conservative ledger: two provider slots per logical
    action, even if only one is used. Do not prune today's ledger/accounts.
    """
    limit = settings.AI_GLOBAL_DAILY_PROVIDER_CALL_LIMIT
    if not limit:
        return
    if not connection.in_atomic_block:
        raise RuntimeError("Global capacity must be reserved inside the request transaction.")
    now = timezone.now()
    if connection.vendor == "postgresql":
        # Cross-account transaction lock; released before the external call.
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [1396856132, now.date().toordinal()])
    # SQLite writers are already serialized by reserve's first owner UPDATE.
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    used = MentorRequest.objects.filter(created_at__gte=start, created_at__lt=start + timedelta(days=1)).count()
    if (used + 1) * MAX_PROVIDER_ATTEMPTS > limit:
        raise MentorError("global_quota_exceeded")


def reserve_daily_request(owner):
    """Called inside the short, owner-serialized reservation transaction.

    Reservations count as attempts, including provider failures and worker crashes.
    Idempotent replays are checked before this function is called.
    """
    usage, _ = DailyUsage.objects.get_or_create(owner=owner, day=timezone.now().date())
    if not DailyUsage.objects.filter(pk=usage.pk, requests__lt=settings.AI_DAILY_REQUEST_LIMIT).update(requests=F("requests") + 1):
        raise MentorError("quota_exceeded")
