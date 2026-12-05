"""Client IP resolution that cannot be spoofed with a forged X-Forwarded-For header (DECISIONS D74).

X-Forwarded-For is only trusted when the TCP peer (REMOTE_ADDR) is one of settings.TRUSTED_PROXIES (Nginx on the same
host); then the LAST entry is used — the one our proxy wrote. Nginx overwrites the header with $remote_addr, so a
client-supplied value never survives. Any request not coming from a trusted proxy is identified by REMOTE_ADDR.
"""

from django.conf import settings


def client_ip(request) -> str | None:
    if request is None:
        return None
    meta = getattr(request, "META", {}) or {}
    remote = meta.get("REMOTE_ADDR")
    xff = meta.get("HTTP_X_FORWARDED_FOR")
    if xff and remote in getattr(settings, "TRUSTED_PROXIES", ["127.0.0.1", "::1"]):
        last = xff.split(",")[-1].strip()
        return last or remote
    return remote
