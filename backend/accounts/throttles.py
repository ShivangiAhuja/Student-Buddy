from core.throttles import SafeScopedRateThrottle


class AuthIPThrottle(SafeScopedRateThrottle):
    """Always limit by peer IP, including authenticated logout requests."""

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}
