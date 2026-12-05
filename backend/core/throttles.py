from rest_framework.throttling import AnonRateThrottle, UserRateThrottle

from core.net import client_ip


class ProxyAwareAnonRateThrottle(AnonRateThrottle):
    """Anonymous throttle keyed by the real client IP (forged X-Forwarded-For cannot reset the counter)."""

    def get_ident(self, request):
        return client_ip(request) or super().get_ident(request)


class ProxyAwareUserRateThrottle(UserRateThrottle):
    def get_ident(self, request):
        return client_ip(request) or super().get_ident(request)


class LoginRateThrottle(ProxyAwareAnonRateThrottle):
    """Stricter, IP-based throttle for login / registration / password-reset / public request endpoints."""

    scope = "login"
