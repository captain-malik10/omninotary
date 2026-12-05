"""Single-origin serving of the built React app (DECISIONS D78).

When settings.SPA_DIST points at frontend/dist, WhiteNoise serves its files (/, /assets/*, /favicon.png) and this view
returns index.html for client-side routes (deep links such as /notary or /matters/12). /api, /admin, /static and /media
are never handled here, so unknown API paths still 404 and uploaded media is never served.
"""

from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404


def spa_index(request, *args, **kwargs):
    index = Path(settings.SPA_DIST) / "index.html"
    if not index.is_file():
        raise Http404("Frontend build not found")
    response = FileResponse(index.open("rb"), content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    return response
