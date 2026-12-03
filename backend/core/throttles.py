from rest_framework.throttling import AnonRateThrottle


class LoginRateThrottle(AnonRateThrottle):
    """Stricter, IP-based throttle for login / registration / password-reset endpoints."""

    scope = "login"
