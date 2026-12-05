"""Render + Supabase + Cloudflare Worker deployment behaviour (DECISIONS D79)."""

import pytest
from django.test import RequestFactory, override_settings

from core.middleware import ForwardedHostMiddleware
from core.net import client_ip

RENDER_PROXIES = ["127.0.0.1", "::1", "10.0.0.0/8", "172.64.0.0/13", "2a06:98c0::/29"]


def _req(remote, xff=None, **extra):
    meta = {"REMOTE_ADDR": remote, **extra}
    if xff is not None:
        meta["HTTP_X_FORWARDED_FOR"] = xff
    return RequestFactory().get("/", **meta)


@override_settings(TRUSTED_PROXIES=RENDER_PROXIES)
@pytest.mark.parametrize(
    "remote, xff, expected",
    [
        # Worker -> Cloudflare (Render's edge) -> Render LB -> gunicorn: visitor is the rightmost untrusted hop
        ("10.204.3.7", "203.0.113.5, 2a06:98c0:3600::103", "203.0.113.5"),
        ("10.204.3.7", "203.0.113.5, 172.68.1.1", "203.0.113.5"),
        # A client prepending fake hops does not change the result
        ("10.204.3.7", "6.6.6.6, 203.0.113.5, 172.68.1.1", "203.0.113.5"),
        # Direct request (peer is not a proxy): X-Forwarded-For is ignored
        ("198.51.100.9", "6.6.6.6", "198.51.100.9"),
        # Garbage in the chain stops trust at that point
        ("10.204.3.7", "not-an-ip, 172.68.1.1", "10.204.3.7"),
        # Only proxies in the chain: fall back to the peer
        ("10.204.3.7", "172.68.1.1", "10.204.3.7"),
    ],
)
def test_client_ip_cidr_rightmost_untrusted(remote, xff, expected):
    assert client_ip(_req(remote, xff)) == expected


@override_settings(TRUSTED_PROXIES=RENDER_PROXIES, USE_X_FORWARDED_HOST=True, ALLOWED_HOSTS=[".workers.dev"])
def test_forwarded_host_first_entry_from_trusted_proxy_only():
    seen = {}

    def view(request):
        seen["host"] = request.get_host()
        return None

    mw = ForwardedHostMiddleware(view)
    mw(_req("10.1.2.3", HTTP_X_FORWARDED_HOST="omninotary.acme.workers.dev, omninotary-api.onrender.com"))
    assert seen["host"] == "omninotary.acme.workers.dev"

    req = _req("198.51.100.9", HTTP_X_FORWARDED_HOST="evil.workers.dev", HTTP_HOST="x.workers.dev")
    mw(req)  # untrusted peer: header dropped, real Host used
    assert seen["host"] == "x.workers.dev" and "HTTP_X_FORWARDED_HOST" not in req.META


@pytest.mark.django_db
def test_signed_download_of_missing_file_is_structured_404(firm_a):
    from pathlib import Path

    from django.conf import settings

    from documents.models import DocumentVersion
    from tests.conftest import api, pdf_file

    r = api(firm_a.lawyer).post(
        "/api/documents/upload", {"title": "Deed", "category": "contract", "file": pdf_file()}, format="multipart"
    )
    assert r.status_code == 201, r.data
    doc_id = r.data["id"]
    v = DocumentVersion.objects.get(document_id=doc_id)
    Path(settings.MEDIA_ROOT, v.file.name).unlink()  # lost with an ephemeral disk
    url = api(firm_a.lawyer).get(f"/api/documents/{doc_id}/download-url").data["url"]
    resp = api().get(url)
    assert resp.status_code == 404 and resp.json()["error"]["code"] == "file_unavailable"


DB_STORAGES = {
    "default": {"BACKEND": "core.storage.DatabaseStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


@pytest.mark.django_db
def test_database_file_storage_seed_download_and_reset(settings):
    """FILE_STORAGE=database (D79): file bytes live in PostgreSQL, survive a lost disk, and reset_demo removes them."""
    import io
    from pathlib import Path

    from django.core.management import call_command

    from accounts.models import User
    from core.models import StoredFile
    from documents.models import DocumentVersion
    from tests.conftest import api

    settings.STORAGES = DB_STORAGES
    settings.ALLOW_DEMO_RESET = True
    call_command("seed_demo", "--if-empty", stdout=io.StringIO())
    versions = DocumentVersion.objects.count()
    assert versions > 0 and StoredFile.objects.count() == versions
    assert not any(p.is_file() for p in Path(settings.MEDIA_ROOT).rglob("*"))  # nothing written to disk

    client = User.objects.get(email="client.d@benadir.example.com")
    doc = api(client).get("/api/portal/documents").json()["results"][0]
    url = api(client).get(f"/api/portal/documents/{doc['id']}/download-url").json()["url"]
    resp = api().get(url)
    assert resp.status_code == 200 and b"".join(resp.streaming_content).startswith(b"%PDF-")

    out = io.StringIO()
    call_command("seed_demo", "--if-empty", stdout=out)  # restart: nothing missing, nothing restored
    assert "Restored" not in out.getvalue()

    call_command("reset_demo", "--yes", stdout=io.StringIO())
    assert not StoredFile.objects.exists()
