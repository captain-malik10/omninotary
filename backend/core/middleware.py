from django.conf import settings

from core.net import is_trusted_proxy


class ForwardedHostMiddleware:
    """Sanitises X-Forwarded-Host before Django uses it (settings.USE_X_FORWARDED_HOST, DECISIONS D79).

    - The header is dropped unless the TCP peer is a trusted proxy (settings.TRUSTED_PROXIES).
    - Proxies may append to it ("public.host, internal.host"); only the first entry, written by the outermost proxy
      (the Cloudflare Worker), is kept. The result is still validated against ALLOWED_HOSTS by Django.
    Does nothing when USE_X_FORWARDED_HOST is off.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(settings, "USE_X_FORWARDED_HOST", False):
            meta = request.META
            value = meta.get("HTTP_X_FORWARDED_HOST")
            if value is not None:
                if not is_trusted_proxy(meta.get("REMOTE_ADDR")):
                    del meta["HTTP_X_FORWARDED_HOST"]
                else:
                    meta["HTTP_X_FORWARDED_HOST"] = value.split(",")[0].strip()
        return self.get_response(request)
