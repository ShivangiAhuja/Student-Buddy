from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request):
    """Public liveness probe, without database access or configuration details."""
    response = Response({"status": "ok", "service": "student-buddy-backend"})
    response["Cache-Control"] = "no-store"
    return response
from django.core.cache import cache
from django.db import connection, DatabaseError
from redis.exceptions import RedisError


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def ready(request):
    """Dependency probe; no configuration, user records or error text in responses."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        cache.get("readiness-probe")
    except (DatabaseError, RedisError):
        response = Response({"status": "unavailable"}, status=503)
    else:
        response = Response({"status": "ok"})
    response["Cache-Control"] = "no-store"
    return response
