"""Client IP resolution that cannot be spoofed with a forged X-Forwarded-For header (DECISIONS D74, D79).

settings.TRUSTED_PROXIES lists the proxies in front of Django, as single IPs or CIDR ranges
(Nginx on the same host: 127.0.0.1; Render + Cloudflare Worker: private ranges + Cloudflare's published ranges).

X-Forwarded-For is only consulted when the TCP peer (REMOTE_ADDR) is a trusted proxy. The chain is then walked from
the RIGHT (entries appended by our own proxies) and the first address that is NOT a trusted proxy is the client.
Everything left of it was supplied by the client and is ignored, so prepending fake entries never helps.
Any request whose peer is not a trusted proxy is identified by REMOTE_ADDR.
"""

import ipaddress
from functools import lru_cache

from django.conf import settings


@lru_cache(maxsize=8)
def _networks(entries: tuple[str, ...]):
    nets = []
    for entry in entries:
        entry = entry.strip()
        if not entry:
            continue
        try:
            nets.append(ipaddress.ip_network(entry, strict=False))
        except ValueError:
            continue
    return tuple(nets)


def _parse(addr):
    try:
        return ipaddress.ip_address((addr or "").strip())
    except ValueError:
        return None


def is_trusted_proxy(addr) -> bool:
    ip = _parse(addr)
    if ip is None:
        return False
    nets = _networks(tuple(getattr(settings, "TRUSTED_PROXIES", ["127.0.0.1", "::1"])))
    return any(ip.version == net.version and ip in net for net in nets)


def client_ip(request) -> str | None:
    if request is None:
        return None
    meta = getattr(request, "META", {}) or {}
    remote = meta.get("REMOTE_ADDR")
    xff = meta.get("HTTP_X_FORWARDED_FOR")
    if not xff or not is_trusted_proxy(remote):
        return remote
    for hop in reversed([h.strip() for h in xff.split(",")]):
        if _parse(hop) is None:
            break  # garbage in the chain: stop trusting it
        if not is_trusted_proxy(hop):
            return hop
    return remote
