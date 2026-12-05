from datetime import timedelta
from unittest import mock

import pytest
from django.db import IntegrityError, connection, transaction
from django.test import override_settings

from comms.models import Notification
from comms.services import send_reminders
from matters.models import Deadline, LegalMatter
from scheduling.models import Appointment

from .conftest import api, docx_file, future_slot, pdf_file, png_file

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- tenant isolation
@pytest.mark.parametrize("path", ["clients", "documents", "matters", "invoices"])
def test_tenant_isolation_lists_are_scoped(firm_a, firm_b, path):
    a, b = api(firm_a.admin), api(firm_b.admin)
    a.post("/api/documents/upload", {"file": pdf_file(), "client": firm_a.client.pk}, format="multipart")
    a.post("/api/matters", {"title": "A", "client": firm_a.client.pk}, format="json")
    a.post("/api/invoices", {"client": firm_a.client.pk, "lines": [{"service": firm_a.affidavit.pk}]}, format="json")
    rows = b.get(f"/api/{path}").data["results"]
    assert all(row.get("tenant") in (None, firm_b.tenant.pk) for row in rows)
    assert a.get(f"/api/{path}").data["count"] >= 1


def test_platform_admin_sees_across_tenants(firm_a, firm_b, platform_admin):
    r = api(platform_admin).get("/api/clients")
    tenants = {c["tenant"] for c in r.data["results"]}
    assert {firm_a.tenant.pk, firm_b.tenant.pk} <= tenants
    r = api(platform_admin).get("/api/clients", {"tenant": firm_b.tenant.pk})
    assert {c["tenant"] for c in r.data["results"]} == {firm_b.tenant.pk}
    assert api(platform_admin).get("/api/audit-events").status_code == 200


def test_cross_tenant_foreign_keys_rejected(firm_a, firm_b):
    r = api(firm_a.assistant).patch("/api/appointments/0", {}, format="json")
    assert r.status_code == 404
    appt = (
        api(firm_a.client_user)
        .post(
            "/api/appointments",
            {"service": firm_a.affidavit.pk, "office": firm_a.office.pk, "start_at": future_slot().isoformat()},
            format="json",
        )
        .data["id"]
    )
    r = api(firm_a.assistant).patch(
        f"/api/appointments/{appt}", {"action": "confirm", "notary": firm_b.notary.pk, "fee": "10"}, format="json"
    )
    assert r.status_code == 400 and "notary" in r.data["error"]["details"]


# ---------------------------------------------------------------- role permissions
def test_role_permissions(firm_a):
    # client cannot use staff endpoints
    assert api(firm_a.client_user).post("/api/clients", {"full_name": "X"}, format="json").status_code == 403
    assert api(firm_a.client_user).get("/api/matters").status_code == 403
    assert api(firm_a.client_user).get("/api/reports/overview").status_code == 403
    # only firm admins manage the catalog / offices / users
    assert (
        api(firm_a.notary).post("/api/services", {"name": "X", "category": "other"}, format="json").status_code == 403
    )
    assert (
        api(firm_a.admin)
        .post(
            "/api/services",
            {"name": "Witnessing", "category": "witnessing", "base_price": "15.00", "modes": ["in_person"]},
            format="json",
        )
        .status_code
        == 201
    )
    assert api(firm_a.lawyer).post("/api/offices", {"name": "Branch"}, format="json").status_code == 403
    assert (
        api(firm_a.assistant).patch(f"/api/users/{firm_a.lawyer.pk}", {"role": "firm_admin"}, format="json").status_code
        == 403
    )
    # lawyers do not drive scheduling transitions; assistants cannot review identities
    appt = (
        api(firm_a.client_user)
        .post(
            "/api/appointments",
            {"service": firm_a.affidavit.pk, "office": firm_a.office.pk, "start_at": future_slot().isoformat()},
            format="json",
        )
        .data["id"]
    )
    assert (
        api(firm_a.lawyer)
        .patch(
            f"/api/appointments/{appt}", {"action": "confirm", "notary": firm_a.notary.pk, "fee": "1"}, format="json"
        )
        .status_code
        == 403
    )
    chk = (
        api(firm_a.assistant)
        .post(
            "/api/identity-checks",
            {"client": firm_a.client.pk, "id_type": "passport", "id_number": "DEMO-ID-0009"},
            format="json",
        )
        .data["id"]
    )
    assert (
        api(firm_a.assistant)
        .post(f"/api/identity-checks/{chk}/review", {"decision": "verify"}, format="json")
        .status_code
        == 403
    )
    # assistants can do intake but cannot open matters
    mid = (
        api(firm_a.assistant)
        .post("/api/matters", {"title": "Intake", "client": firm_a.client.pk}, format="json")
        .data["id"]
    )
    assert api(firm_a.assistant).post(f"/api/matters/{mid}/open").status_code == 403
    # clients may only cancel
    r = api(firm_a.client_user).patch(f"/api/appointments/{appt}", {"action": "confirm"}, format="json")
    assert r.status_code == 403
    r = api(firm_a.client_user).patch(f"/api/appointments/{appt}", {"action": "cancel"}, format="json")
    assert r.status_code == 400 and "status_reason" in r.data["error"]["details"]


def test_assistant_cannot_update_restricted_task(firm_a):
    mid = api(firm_a.lawyer).post("/api/matters", {"title": "M", "client": firm_a.client.pk}, format="json").data["id"]
    t = (
        api(firm_a.lawyer)
        .post(f"/api/matters/{mid}/tasks", {"title": "Privileged research", "is_restricted": True}, format="json")
        .data["id"]
    )
    assert api(firm_a.assistant).patch(f"/api/tasks/{t}", {"title": "x"}, format="json").status_code == 403
    assert (
        api(firm_a.assistant).post(f"/api/tasks/{t}/transition", {"status": "in_progress"}, format="json").status_code
        == 403
    )
    assert (
        api(firm_a.lawyer).post(f"/api/tasks/{t}/transition", {"status": "in_progress"}, format="json").status_code
        == 200
    )


def test_task_priority_ordering(firm_a):
    mid = api(firm_a.lawyer).post("/api/matters", {"title": "M", "client": firm_a.client.pk}, format="json").data["id"]
    for p in ("low", "urgent", "medium", "high"):
        api(firm_a.lawyer).post(f"/api/matters/{mid}/tasks", {"title": p, "priority": p}, format="json")
    titles = [t["title"] for t in api(firm_a.lawyer).get("/api/tasks", {"matter": mid}).data["results"]]
    assert titles == ["urgent", "high", "medium", "low"]


def test_invalid_appointment_transition_is_structured_409(firm_a):
    appt = (
        api(firm_a.client_user)
        .post(
            "/api/appointments",
            {"service": firm_a.affidavit.pk, "office": firm_a.office.pk, "start_at": future_slot().isoformat()},
            format="json",
        )
        .data["id"]
    )
    s = api(firm_a.assistant)
    assert (
        s.patch(
            f"/api/appointments/{appt}", {"action": "reject", "status_reason": "No capacity"}, format="json"
        ).status_code
        == 200
    )
    r = s.patch(
        f"/api/appointments/{appt}", {"action": "confirm", "notary": firm_a.notary.pk, "fee": "5"}, format="json"
    )
    assert r.status_code == 409
    assert r.data["error"]["code"] == "invalid_transition"
    assert r.data["error"]["details"]["current_status"] == "rejected"


def test_return_for_evidence_and_outside_availability(firm_a):
    s = api(firm_a.assistant)
    appt = (
        api(firm_a.client_user)
        .post(
            "/api/appointments",
            {"service": firm_a.affidavit.pk, "office": firm_a.office.pk, "start_at": future_slot(hour=20).isoformat()},
            format="json",
        )
        .data["id"]
    )
    r = s.patch(
        f"/api/appointments/{appt}", {"action": "confirm", "notary": firm_a.notary.pk, "fee": "5"}, format="json"
    )
    assert r.status_code == 409 and r.data["error"]["code"] == "outside_availability"
    r = s.patch(
        f"/api/appointments/{appt}",
        {"action": "return_for_evidence", "status_reason": "Please upload the original deed"},
        format="json",
    )
    assert r.status_code == 200 and r.data["status"] == "returned_for_evidence"
    r = s.patch(
        f"/api/appointments/{appt}",
        {"action": "confirm", "notary": firm_a.notary.pk, "fee": "5", "start_at": future_slot(hour=9).isoformat()},
        format="json",
    )
    assert r.status_code == 200 and r.data["status"] == "confirmed"
    r = s.patch(
        f"/api/appointments/{appt}",
        {"action": "reschedule", "status_reason": "Client asked", "start_at": future_slot(days=3, hour=14).isoformat()},
        format="json",
    )
    assert r.status_code == 200 and r.data["status"] == "rescheduled"


# ---------------------------------------------------------------- uploads
def test_upload_type_and_size_limits(firm_a, settings):
    s = api(firm_a.lawyer)
    for f in (pdf_file(), png_file(), docx_file()):
        assert s.post("/api/documents/upload", {"file": f}, format="multipart").status_code == 201
    from django.core.files.uploadedfile import SimpleUploadedFile

    bad_ext = SimpleUploadedFile("script.exe", b"MZ\x90\x00", content_type="application/pdf")
    r = s.post("/api/documents/upload", {"file": bad_ext}, format="multipart")
    assert r.status_code == 400 and "not allowed" in r.data["error"]["message"]
    spoofed = SimpleUploadedFile("fake.pdf", b"<html>not a pdf</html>", content_type="application/pdf")
    r = s.post("/api/documents/upload", {"file": spoofed}, format="multipart")
    assert r.status_code == 400 and "does not match" in r.data["error"]["message"]
    settings.UPLOAD_MAX_BYTES = 1024
    big = SimpleUploadedFile("big.pdf", b"%PDF-1.4\n" + b"0" * 2048, content_type="application/pdf")
    r = s.post("/api/documents/upload", {"file": big}, format="multipart")
    assert r.status_code == 400 and "too large" in r.data["error"]["message"]


def test_document_search_and_sensitive_access(firm_a):
    law, law2, notary, admin = (api(firm_a.lawyer), api(firm_a.lawyer2), api(firm_a.notary), api(firm_a.admin))
    mid = law.post(
        "/api/matters", {"title": "Sensitive", "client": firm_a.client.pk, "is_sensitive": True}, format="json"
    ).data["id"]
    law.post(f"/api/matters/{mid}/assign-lawyer", {"lawyer": firm_a.lawyer.pk}, format="json")
    doc = law.post(
        "/api/documents/upload",
        {
            "file": pdf_file(),
            "title": "Board minutes",
            "matter": mid,
            "tags": ["board", "Confidential"],
            "folder": "Corporate",
        },
        format="multipart",
    ).data["id"]
    assert law.get("/api/documents", {"tag": "confidential"}).data["count"] == 1
    assert law.get("/api/documents", {"search": "minutes"}).data["count"] == 1
    assert law.get("/api/documents", {"folder": "Corporate"}).data["count"] == 1
    assert admin.get(f"/api/documents/{doc}").status_code == 200
    assert law2.get(f"/api/documents/{doc}").status_code == 404  # not on the team
    assert notary.get(f"/api/documents/{doc}").status_code == 404
    LegalMatter.objects.get(pk=mid).team.add(firm_a.lawyer2)
    assert law2.get(f"/api/documents/{doc}").status_code == 200


# ---------------------------------------------------------------- DB-level guarantees
def test_journal_immutability_at_db_level(firm_a):
    from tests.test_scenarios import _completed_act

    _, entry = _completed_act(firm_a)
    with pytest.raises(IntegrityError, match="append-only"):
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("UPDATE notary_notaryjournalentry SET snapshot = '{}'::jsonb WHERE id = %s", [entry["id"]])
    with pytest.raises(IntegrityError, match="append-only"):
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("DELETE FROM notary_notaryjournalentry")
    with connection.cursor() as cur:
        cur.execute(
            "SELECT tgname FROM pg_trigger WHERE tgrelid = 'notary_notaryjournalentry'::regclass "
            "AND NOT tgisinternal ORDER BY 1"
        )
        assert [r[0] for r in cur.fetchall()] == ["notary_journal_immutable", "notary_journal_no_truncate"]


def test_double_booking_blocked_by_exclusion_constraint(firm_a):
    start = future_slot(days=7, hour=10)
    common = dict(
        tenant=firm_a.tenant,
        service=firm_a.affidavit,
        notary=firm_a.notary,
        office=firm_a.office,
        status=Appointment.Status.CONFIRMED,
        fee=10,
    )
    Appointment.objects.create(client=firm_a.client, start_at=start, end_at=start + timedelta(minutes=30), **common)
    with pytest.raises(IntegrityError, match="appointment_no_notary_overlap"):
        with transaction.atomic():
            Appointment.objects.create(
                client=firm_a.client2,
                start_at=start + timedelta(minutes=10),
                end_at=start + timedelta(minutes=40),
                **common,
            )
    # Adjacent slot and non-blocking statuses are fine
    Appointment.objects.create(
        client=firm_a.client2, start_at=start + timedelta(minutes=30), end_at=start + timedelta(minutes=60), **common
    )
    Appointment.objects.create(
        client=firm_a.client2,
        start_at=start,
        end_at=start + timedelta(minutes=30),
        **{**common, "status": Appointment.Status.REQUESTED},
    )


# ---------------------------------------------------------------- signed URLs
def test_signed_download_url_expires(firm_a):
    law = api(firm_a.lawyer)
    doc = law.post("/api/documents/upload", {"file": pdf_file(), "client": firm_a.client.pk}, format="multipart").data[
        "id"
    ]
    r = law.get(f"/api/documents/{doc}/download-url", {"disposition": "inline"})
    assert r.status_code == 200 and r.data["expires_in"] == 300
    url = r.data["url"]
    anon = api()
    resp = anon.get(url)
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/pdf" and resp["Content-Disposition"].startswith("inline")
    assert b"".join(resp.streaming_content).startswith(b"%PDF")

    import time as _time

    later = _time.time() + 301
    with mock.patch("django.core.signing.time.time", return_value=later):
        expired = anon.get(url)
    assert expired.status_code == 410 and expired.data["error"]["code"] == "link_expired"
    tampered = anon.get(url[:-3] + "abc")
    assert tampered.status_code == 403 and tampered.data["error"]["code"] == "invalid_link"
    # client of another file cannot obtain a link
    assert api(firm_a.client2_user).get(f"/api/documents/{doc}/download-url").status_code == 404


def test_media_is_not_publicly_routed(firm_a):
    assert api().get("/media/tenants/1/documents/1/v1.pdf").status_code == 404


# ---------------------------------------------------------------- templates → PDF
def test_template_review_approval_and_pdf_export(firm_a):
    law = api(firm_a.lawyer)
    tpl = law.post(
        "/api/templates",
        {
            "name": "Affidavit of residence",
            "category": "affidavit",
            "body": "I, {{client_name}}, reside at {{address}}.",
            "fields": [{"name": "client_name", "required": True}, {"name": "address", "required": True}],
        },
        format="json",
    ).data["id"]
    r = law.post(f"/api/templates/{tpl}/render", {"values": {"client_name": "Demo Person"}}, format="json")
    assert r.status_code == 400 and "address" in r.data["error"]["message"]
    r = law.post(
        f"/api/templates/{tpl}/render",
        {"values": {"client_name": "Demo Person", "address": "1 Demo St"}},
        format="json",
    )
    assert r.data["rendered"] == "I, Demo Person, reside at 1 Demo St."
    values = {"client_name": "Demo Person", "address": "1 Demo St"}
    r = law.post(f"/api/templates/{tpl}/export-pdf", {"values": values}, format="json")
    assert r.status_code == 409 and r.data["error"]["code"] == "template_not_approved"
    approval = law.post(f"/api/templates/{tpl}/submit-review", {"approver": firm_a.lawyer2.pk}, format="json").data[
        "approval"
    ]
    api(firm_a.lawyer2).post(f"/api/approvals/{approval}/approve", {}, format="json")
    r = law.post(f"/api/templates/{tpl}/export-pdf", {"values": values, "client": firm_a.client.pk}, format="json")
    assert r.status_code == 201, r.content
    assert r.data["category"] == "final" and r.data["version"]["mime_type"] == "application/pdf"
    from documents.models import DocumentVersion

    content = DocumentVersion.objects.get(pk=r.data["version"]["id"]).file.read()
    assert content.startswith(b"%PDF")


# ---------------------------------------------------------------- reminders
def test_send_reminders_creates_demo_notifications(firm_a):
    from django.utils import timezone

    soon = timezone.now() + timedelta(hours=3)
    appt = Appointment.objects.create(
        tenant=firm_a.tenant,
        client=firm_a.client,
        service=firm_a.affidavit,
        notary=firm_a.notary,
        office=firm_a.office,
        status="confirmed",
        fee=10,
        start_at=soon,
        end_at=soon + timedelta(minutes=30),
    )
    mid = api(firm_a.lawyer).post("/api/matters", {"title": "M", "client": firm_a.client.pk}, format="json").data["id"]
    LegalMatter.objects.filter(pk=mid).update(responsible_lawyer=firm_a.lawyer)
    Deadline.objects.create(
        tenant=firm_a.tenant,
        matter_id=mid,
        title="File defence",
        due_at=timezone.now() + timedelta(days=2),
        remind_days_before=3,
    )
    Deadline.objects.create(
        tenant=firm_a.tenant,
        matter_id=mid,
        title="Far away",
        due_at=timezone.now() + timedelta(days=30),
        remind_days_before=3,
    )
    counts = send_reminders()
    assert counts == {"appointments": 1, "deadlines": 1}
    assert send_reminders() == {"appointments": 0, "deadlines": 0}  # idempotent
    appt.refresh_from_db()
    assert appt.reminder_sent_at is not None
    n = Notification.objects.filter(user=firm_a.client_user, type="reminder").get()
    assert n.channel == "sms_demo" and n.is_demo is True
    assert Notification.objects.filter(user=firm_a.lawyer, type="deadline").count() == 1


# ---------------------------------------------------------------- public endpoints
def test_public_directory_and_appointment_request(firm_a):
    r = api().get("/api/public/alpha/services")
    assert r.status_code == 200 and {s["name"] for s in r.data} == {"Affidavit", "Certified copy"}
    r = api().post(
        "/api/public/alpha/appointment-requests",
        {
            "full_name": "Public Person",
            "email": "public@example.com",
            "service": firm_a.affidavit.pk,
            "office": firm_a.office.pk,
            "start_at": future_slot().isoformat(),
            "consent_data_processing": "true",
            "files": [pdf_file("supporting.pdf")],
        },
        format="multipart",
    )
    assert r.status_code == 201, r.content
    assert r.data["client_created"] is True and len(r.data["documents"]) == 1
    appt = Appointment.objects.get(pk=r.data["appointment"]["id"])
    assert appt.status == "requested" and appt.client.email == "public@example.com"
    # Same email links to the same client
    r2 = api().post(
        "/api/public/alpha/appointment-requests",
        {
            "full_name": "Public Person",
            "email": "PUBLIC@example.com",
            "service": firm_a.affidavit.pk,
            "start_at": future_slot(days=3).isoformat(),
            "consent_data_processing": True,
        },
        format="json",
    )
    assert r2.status_code == 201 and r2.data["client_created"] is False
    # Consent is mandatory; unknown firm → 404
    r3 = api().post(
        "/api/public/alpha/appointment-requests",
        {
            "full_name": "X",
            "email": "x@example.com",
            "service": firm_a.affidavit.pk,
            "start_at": future_slot().isoformat(),
            "consent_data_processing": False,
        },
        format="json",
    )
    assert r3.status_code == 400
    assert api().get("/api/public/unknown/services").status_code == 404


@override_settings(DEBUG=False)
def test_identity_simulation_uses_demo_adapter(firm_a):
    s = api(firm_a.assistant)
    ok = s.post(
        "/api/identity-checks",
        {"client": firm_a.client.pk, "id_type": "passport", "id_number": "DEMO-ID-0042"},
        format="json",
    ).data
    assert ok["id_number_masked"] == "DEMO-ID-0042"
    r = api(firm_a.notary).post(f"/api/identity-checks/{ok['id']}/review", {"decision": "simulate"}, format="json")
    assert r.data["status"] == "verified" and r.data["method"] == "demo_simulated" and r.data["is_demo"] is True
    bad = s.post(
        "/api/identity-checks",
        {"client": firm_a.client2.pk, "id_type": "passport", "id_number": "A1234567"},
        format="json",
    ).data
    assert bad["id_number_masked"] == "****4567"
    r = api(firm_a.notary).post(f"/api/identity-checks/{bad['id']}/review", {"decision": "simulate"}, format="json")
    assert r.data["status"] == "rejected" and r.data["rejection_reason"]
    r = api(firm_a.notary).post(f"/api/identity-checks/{bad['id']}/review", {"decision": "verify"}, format="json")
    assert r.status_code == 409
    firm_a.client2.refresh_from_db()
    assert firm_a.client2.identification_status == "rejected"


# ---------------------------------------------------------------- revenue visibility (Part 3, D53)
def test_revenue_visible_only_to_admin_and_lawyer(firm_a, platform_admin):
    s = api(firm_a.lawyer)
    inv = s.post(
        "/api/invoices", {"client": firm_a.client.pk, "lines": [{"service": firm_a.certified_copy.pk}]}, format="json"
    ).data["id"]
    s.post(f"/api/invoices/{inv}/issue")
    s.post(f"/api/invoices/{inv}/pay", {}, format="json")
    for user in (firm_a.admin, firm_a.lawyer, platform_admin):
        data = api(user).get("/api/reports/overview").data
        assert data["revenue_visible"] is True and "revenue" in data, user.role_id
        csv_text = api(user).get("/api/reports/export").content.decode()
        assert "revenue," in csv_text, user.role_id
    for user in (firm_a.notary, firm_a.assistant):
        data = api(user).get("/api/reports/overview").data
        assert data["revenue_visible"] is False and "revenue" not in data, user.role_id
        assert "appointments" in data and "workload" in data and "overdue_tasks" in data
        csv_text = api(user).get("/api/reports/export").content.decode()
        assert "revenue" not in csv_text and "appointments," in csv_text, user.role_id


def test_remote_mode_requires_jurisdiction_setting(firm_a):
    """D76: remote_demo bookings are refused (409) unless jurisdiction_settings.remote_notarization_allowed is true."""
    start = future_slot(days=4, hour=10).isoformat()
    body = {"service": firm_a.affidavit.pk, "office": firm_a.office.pk, "start_at": start, "mode": "remote_demo"}
    # staff endpoint
    r = api(firm_a.assistant).post("/api/appointments", {**body, "client": firm_a.client.pk}, format="json")
    assert r.status_code == 409 and r.data["error"]["code"] == "remote_notarization_not_allowed"
    # client portal
    r = api(firm_a.client_user).post("/api/portal/appointments", body, format="json")
    assert r.status_code == 409 and r.data["error"]["code"] == "remote_notarization_not_allowed"
    # public request form
    r = api().post(
        "/api/public/alpha/appointment-requests",
        {**body, "full_name": "Remote Person", "email": "remote@example.com", "consent_data_processing": True},
        format="json",
    )
    assert r.status_code == 409 and r.data["error"]["code"] == "remote_notarization_not_allowed"
    # allowed once the jurisdiction permits it
    firm_a.tenant.jurisdiction_settings = {**firm_a.tenant.jurisdiction_settings, "remote_notarization_allowed": True}
    firm_a.tenant.save()
    r = api(firm_a.client_user).post("/api/portal/appointments", body, format="json")
    assert r.status_code == 201 and r.data["mode"] == "remote_demo"


def test_sensitive_matter_children_visible_only_to_team(firm_a):
    """D77: children of a sensitive matter are visible to the responsible lawyer, the team and firm admin only."""
    law = api(firm_a.lawyer)
    mid = law.post(
        "/api/matters", {"title": "Secret M&A", "client": firm_a.client.pk, "is_sensitive": True}, format="json"
    ).data["id"]
    law.post(f"/api/matters/{mid}/assign-lawyer", {"lawyer": firm_a.lawyer.pk}, format="json")
    task = law.post(f"/api/matters/{mid}/tasks", {"title": "Due diligence"}, format="json").data["id"]
    law.post(f"/api/tasks/{task}/comments", {"body": "confidential note"}, format="json")
    law.post(
        "/api/deadlines", {"matter": mid, "title": "Signing", "due_at": future_slot(days=5).isoformat()}, format="json"
    )
    law.post("/api/matter-parties", {"matter": mid, "name": "Target Co", "role": "related_party"}, format="json")
    law.post(
        "/api/messages", {"client": firm_a.client.pk, "matter": mid, "body": "Draft term sheet attached"}, format="json"
    )
    paths = {
        "matters": f"/api/matters/{mid}",
        "tasks": "/api/tasks",
        "task-comments": "/api/task-comments",
        "deadlines": "/api/deadlines",
        "matter-parties": "/api/matter-parties",
        "messages": "/api/messages",
    }

    def sees(user):
        c = api(user)
        out = {"matters": c.get(paths["matters"]).status_code == 200}
        for k in ("tasks", "task-comments", "deadlines", "matter-parties", "messages"):
            rows = c.get(paths[k], {"page_size": 500}).data["results"]
            out[k] = any(r.get("matter") == mid or r.get("task") == task for r in rows)
        return out

    outsider = sees(firm_a.lawyer2)
    assert not any(outsider.values()), outsider
    assert api(firm_a.lawyer2).get(f"/api/matters/{mid}/tasks").status_code == 404
    assert all(sees(firm_a.lawyer).values())  # responsible lawyer
    assert all(sees(firm_a.admin).values())  # firm admin
    LegalMatter.objects.get(pk=mid).team.add(firm_a.lawyer2)
    assert all(sees(firm_a.lawyer2).values())  # added to the team
    # the client still sees its own non-internal message in the portal
    bodies = [m["body"] for m in api(firm_a.client_user).get("/api/portal/messages").data["results"]]
    assert "Draft term sheet attached" in bodies
