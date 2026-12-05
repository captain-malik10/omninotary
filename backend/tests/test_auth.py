import re

import pytest
from django.core import mail

from accounts.models import Invitation, User
from audit.models import AuditEvent
from clients.models import Client

from .conftest import PASSWORD, api

pytestmark = pytest.mark.django_db


def test_login_returns_tokens_and_profile(firm_a):
    r = api().post("/api/auth/login", {"email": firm_a.notary.email.upper(), "password": PASSWORD}, format="json")
    assert r.status_code == 200, r.content
    assert r.data["access"] and r.data["refresh"]
    assert r.data["user"]["role"] == "notary" and r.data["user"]["tenant"]["slug"] == "alpha"
    assert AuditEvent.objects.filter(action="auth.login", actor=firm_a.notary).exists()
    me = api()
    me.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    assert me.get("/api/auth/me").data["email"] == firm_a.notary.email


def test_login_failure_and_error_format(firm_a):
    r = api().post("/api/auth/login", {"email": firm_a.notary.email, "password": "wrong"}, format="json")
    assert r.status_code == 401
    assert set(r.data) == {"error"} and set(r.data["error"]) == {"code", "message", "details"}
    assert r.data["error"]["code"] == "invalid_credentials"
    assert AuditEvent.objects.filter(action="auth.login_failed").exists()

    r = api().get("/api/clients")
    assert r.status_code == 401 and r.data["error"]["code"] == "not_authenticated"

    r = api(firm_a.lawyer).post("/api/matters", {"title": ""}, format="json")
    assert r.status_code == 400
    assert r.data["error"]["code"] == "validation_error"
    assert "title" in r.data["error"]["details"] and "client" in r.data["error"]["details"]

    r = api(firm_a.lawyer).get("/api/matters/999999")
    assert r.status_code == 404 and r.data["error"]["code"] == "not_found"


def test_login_is_rate_limited(firm_a, settings):
    codes = [
        api().post("/api/auth/login", {"email": "x@example.com", "password": "nope"}, format="json").status_code
        for _ in range(12)
    ]
    assert 429 in codes
    r = api().post("/api/auth/login", {"email": "x@example.com", "password": "nope"}, format="json")
    assert r.data["error"]["code"] == "throttled"


def test_logout_blacklists_refresh_token(firm_a):
    r = api().post("/api/auth/login", {"email": firm_a.lawyer.email, "password": PASSWORD}, format="json")
    refresh = r.data["refresh"]
    c = api()
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    assert c.post("/api/auth/logout", {"refresh": refresh}, format="json").status_code == 205
    r = api().post("/api/auth/refresh", {"refresh": refresh}, format="json")
    assert r.status_code == 401


def test_client_self_registration_links_existing_client(firm_a):
    Client.objects.create(tenant=firm_a.tenant, full_name="Walk-in Person", email="walkin@example.com")
    r = api().post(
        "/api/auth/register",
        {"tenant_slug": "alpha", "email": "walkin@example.com", "full_name": "Walk-in Person", "password": PASSWORD},
        format="json",
    )
    assert r.status_code == 201, r.content
    user = User.objects.get(email="walkin@example.com")
    assert user.role_id == "client" and user.tenant == firm_a.tenant
    assert Client.objects.get(email="walkin@example.com").portal_user == user
    r = api().post(
        "/api/auth/register",
        {"tenant_slug": "nope", "email": "a@example.com", "full_name": "A", "password": PASSWORD},
        format="json",
    )
    assert r.status_code == 400 and "tenant_slug" in r.data["error"]["details"]


def test_invite_and_accept(firm_a):
    r = api(firm_a.admin).post("/api/auth/invite", {"email": "new.lawyer@example.com", "role": "lawyer"}, format="json")
    assert r.status_code == 201, r.content
    assert len(mail.outbox) == 1
    token = Invitation.objects.get(email="new.lawyer@example.com").token
    assert (
        api(firm_a.lawyer)
        .post("/api/auth/invite", {"email": "x@example.com", "role": "lawyer"}, format="json")
        .status_code
        == 403
    )
    r = api().post(
        "/api/auth/accept-invite", {"token": token, "full_name": "New Lawyer", "password": PASSWORD}, format="json"
    )
    assert r.status_code == 201 and r.data["user"]["role"] == "lawyer"
    r = api().post(
        "/api/auth/accept-invite", {"token": token, "full_name": "Again", "password": PASSWORD}, format="json"
    )
    assert r.status_code == 400  # single use


def test_password_reset_flow(firm_a):
    r = api().post("/api/auth/password-reset", {"email": firm_a.assistant.email}, format="json")
    assert r.status_code == 200 and len(mail.outbox) == 1
    m = re.search(r"uid=([^&\s]+)&token=([^\s]+)", mail.outbox[0].body)
    r = api().post(
        "/api/auth/password-reset/confirm",
        {"uid": m.group(1), "token": m.group(2), "new_password": "An0ther!Strong-pass"},
        format="json",
    )
    assert r.status_code == 200
    assert (
        api()
        .post("/api/auth/login", {"email": firm_a.assistant.email, "password": "An0ther!Strong-pass"}, format="json")
        .status_code
        == 200
    )
    # Unknown emails get the same answer (no enumeration)
    assert api().post("/api/auth/password-reset", {"email": "nobody@example.com"}, format="json").status_code == 200


def test_rotated_refresh_token_cannot_be_reused(firm_a):
    first = api().post("/api/auth/login", {"email": firm_a.notary.email, "password": PASSWORD}, format="json").data
    r1 = api().post("/api/auth/refresh", {"refresh": first["refresh"]}, format="json")
    assert r1.status_code == 200 and r1.data["refresh"] != first["refresh"]  # rotated
    replay = api().post("/api/auth/refresh", {"refresh": first["refresh"]}, format="json")
    assert replay.status_code == 401  # old token blacklisted after rotation
    r2 = api().post("/api/auth/refresh", {"refresh": r1.data["refresh"]}, format="json")
    assert r2.status_code == 200  # the new one works (and rotates again)


def test_forged_x_forwarded_for_does_not_reset_login_throttle(firm_a):
    """D74: rotating a fake X-Forwarded-For must not give an attacker a fresh throttle bucket."""
    from rest_framework.test import APIClient

    def attempt(xff, remote):
        return (
            APIClient(REMOTE_ADDR=remote)
            .post(
                "/api/auth/login",
                {"email": "x@example.com", "password": "nope"},
                format="json",
                HTTP_X_FORWARDED_FOR=xff,
            )
            .status_code
        )

    # Direct client (not a trusted proxy): X-Forwarded-For is ignored entirely.
    codes = [attempt(f"10.0.0.{i}", "198.51.100.9") for i in range(12)]
    assert 429 in codes
    # Behind Nginx (peer 127.0.0.1): only the last, proxy-written entry counts; forged first entries are ignored.
    codes = [attempt(f"10.9.9.{i}, 203.0.113.7", "127.0.0.1") for i in range(12)]
    assert 429 in codes


def test_audit_ip_is_not_spoofable(firm_a):
    from rest_framework.test import APIClient

    from audit.models import AuditEvent

    APIClient(REMOTE_ADDR="198.51.100.20").post(
        "/api/auth/login",
        {"email": firm_a.notary.email, "password": PASSWORD},
        format="json",
        HTTP_X_FORWARDED_FOR="6.6.6.6",
    )
    ev = AuditEvent.objects.filter(action="auth.login", actor=firm_a.notary).latest("created_at")
    assert ev.ip_address == "198.51.100.20"
