"""Shared fixtures. All tests use rollback-based `django_db` (never transaction=True — see DECISIONS D31)."""
import io
import zipfile
from datetime import time, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Office, Tenant, User
from clients.models import Client
from scheduling.models import Availability, Service

PASSWORD = "Str0ng!Passw0rd-demo"

PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def pdf_file(name="evidence.pdf", content=PDF_BYTES):
    return SimpleUploadedFile(name, content, content_type="application/pdf")


def png_file(name="scan.png"):
    return SimpleUploadedFile(name, PNG_BYTES, content_type="image/png")


def docx_file(name="draft.docx"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")
    return SimpleUploadedFile(name, buf.getvalue(),
                              content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


def future_slot(days=2, hour=10, minute=0):
    """A tz-aware datetime in the future at a fixed local (Africa/Mogadishu) time."""
    local = timezone.localtime() + timedelta(days=days)
    return local.replace(hour=hour, minute=minute, second=0, microsecond=0)


def api(user=None):
    c = APIClient()
    if user is not None:
        c.force_authenticate(user)
    return c


@pytest.fixture(autouse=True)
def _isolation(settings, tmp_path):
    cache.clear()  # throttling counters
    settings.MEDIA_ROOT = str(tmp_path / "media")
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # speed only (tests)
    yield
    cache.clear()


def _firm(slug):
    tenant = Tenant.objects.create(name=f"{slug.title()} Notary & Law", slug=slug,
                                   jurisdiction_settings={"currency": "USD", "identity_check_validity_days": 365})
    office = Office.objects.create(tenant=tenant, name=f"{slug.title()} HQ", address="DEMO address",
                                   timezone="Africa/Mogadishu")

    def mk(role, name):
        return User.objects.create_user(email=f"{role}@{slug}.example.com", password=PASSWORD, full_name=name,
                                        role_id=role, tenant=tenant, office=office)

    ns = SimpleNamespace(tenant=tenant, office=office)
    ns.admin = mk("firm_admin", f"{slug} Admin")
    ns.notary = mk("notary", f"{slug} Notary")
    ns.notary2 = User.objects.create_user(email=f"notary2@{slug}.example.com", password=PASSWORD,
                                          full_name=f"{slug} Notary Two", role_id="notary", tenant=tenant,
                                          office=office)
    ns.lawyer = mk("lawyer", f"{slug} Lawyer")
    ns.lawyer2 = User.objects.create_user(email=f"lawyer2@{slug}.example.com", password=PASSWORD,
                                          full_name=f"{slug} Senior Lawyer", role_id="lawyer", tenant=tenant,
                                          office=office)
    ns.assistant = mk("assistant", f"{slug} Assistant")
    ns.client_user = mk("client", f"{slug} Client One")
    ns.client = Client.objects.create(tenant=tenant, full_name=f"{slug} Client One", email=ns.client_user.email,
                                      portal_user=ns.client_user)
    ns.client2_user = User.objects.create_user(email=f"client2@{slug}.example.com", password=PASSWORD,
                                               full_name=f"{slug} Client Two", role_id="client", tenant=tenant)
    ns.client2 = Client.objects.create(tenant=tenant, full_name=f"{slug} Client Two", email=ns.client2_user.email,
                                       portal_user=ns.client2_user)
    ns.affidavit = Service.objects.create(tenant=tenant, name="Affidavit", category="affidavit",
                                          base_price=Decimal("50.00"), tax_rate=Decimal("10.00"), duration_minutes=30,
                                          required_documents=["identity", "original_document"],
                                          modes=["in_person", "remote_demo"])
    ns.certified_copy = Service.objects.create(tenant=tenant, name="Certified copy", category="certified_copy",
                                               base_price=Decimal("20.00"), tax_rate=Decimal("0"),
                                               duration_minutes=30, required_documents=["original_document"],
                                               modes=["in_person"])
    for notary in (ns.notary, ns.notary2):
        for wd in range(7):
            Availability.objects.create(tenant=tenant, notary=notary, office=office, weekday=wd,
                                        start_time=time(8, 0), end_time=time(18, 0))
    return ns


@pytest.fixture
def firm_a(db):
    return _firm("alpha")


@pytest.fixture
def firm_b(db):
    return _firm("beta")


@pytest.fixture
def platform_admin(db):
    return User.objects.create_superuser(email="platform@example.com", password=PASSWORD)
