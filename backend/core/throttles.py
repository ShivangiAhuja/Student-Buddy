from redis.exceptions import RedisError
from rest_framework.exceptions import APIException
from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle
from django.conf import settings


class LimiterUnavailable(APIException):
    status_code = 503
    default_detail = {"code": "limiter_unavailable",
                      "message": "Request limiting is temporarily unavailable. Please try again later."}


class SafeScopedRateThrottle(ScopedRateThrottle):
    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except RedisError:
            raise LimiterUnavailable() from None


class GlobalAIThrottle(SimpleRateThrottle):
    """Shared best-effort request-rate guard, not a provider billing/spend limit."""
    scope = "ai_global"

    def get_rate(self):
        return settings.AI_GLOBAL_REQUEST_RATE

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": "all-users"}

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except RedisError:
            raise LimiterUnavailable() from None


class GlobalRegisterThrottle(GlobalAIThrottle):
    scope = "register_global"

    def get_rate(self):
        return settings.AUTH_GLOBAL_REGISTER_RATE
