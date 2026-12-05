"""PDF §9 acceptance scenarios A1–A8, end-to-end through the REST API on PostgreSQL."""

import csv
import io
from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection, transaction
from django.db.utils import DatabaseError

from billing.models import Invoice
from documents.models import Document
from notary.models import ImmutableRecordError, NotaryJournalEntry
from scheduling.models import Appointment

from .conftest import api, future_slot, pdf_file

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- helpers
def book_and_confirm(firm, client_user, notary, start, service=None):
    service = service or firm.affidavit
    r = api(client_user).post(
        "/api/appointments",
        {"service": service.pk, "office": firm.office.pk, "start_at": start.isoformat(), "mode": "in_person"},
        format="json",
    )
    assert r.status_code == 201, r.content
    appt_id = r.data["id"]
    r = api(firm.assistant).patch(
        f"/api/appointments/{appt_id}", {"action": "confirm", "notary": notary.pk, "fee": "55.00"}, format="json"
    )
    return appt_id, r


def verified_client_with_evidence(firm, client):
    """Upload ID evidence + verify it; upload original document. Returns (identity_doc_id, original_doc_id)."""
    r = api(firm.assistant).post(
        "/api/identity-checks",
        {
            "client": client.pk,
            "id_type": "national_id",
            "id_number": "DEMO-ID-0001",
            "evidence_file": pdf_file("id.pdf"),
        },
        format="multipart",
    )
    assert r.status_code == 201, r.content
    check_id, id_doc = r.data["id"], r.data["evidence_document"]
    r = api(firm.notary).post(f"/api/identity-checks/{check_id}/review", {"decision": "verify"}, format="json")
    assert r.status_code == 200 and r.data["status"] == "verified", r.content
    r = api(firm.assistant).post(
        "/api/documents/upload",
        {"file": pdf_file("deed.pdf"), "title": "Original deed", "category": "original_document", "client": client.pk},
        format="multipart",
    )
    assert r.status_code == 201, r.content
    return id_doc, r.data["id"]


# ---------------------------------------------------------------- A1
def test_scenario_1_booking_confirmation_without_double_booking(firm_a):
    start = future_slot(days=3, hour=10)
    appt_id, r = book_and_confirm(firm_a, firm_a.client_user, firm_a.notary, start)
    assert r.status_code == 200, r.content
    assert r.data["status"] == "confirmed" and r.data["notary"] == firm_a.notary.pk
    assert Decimal(r.data["fee"]) == Decimal("55.00")

    # Calendar (staff) shows the confirmed slot for the notary
    cal = api(firm_a.assistant).get("/api/appointments", {"notary": firm_a.notary.pk, "status": "confirmed"})
    assert [a["id"] for a in cal.data["results"]] == [appt_id]

    # Free-slot calendar no longer offers 10:00
    slots = api(firm_a.assistant).get(
        "/api/appointments/slots",
        {"notary": firm_a.notary.pk, "service": firm_a.affidavit.pk, "date": start.date().isoformat()},
    )
    starts = {s["start_at"][:16] for s in slots.data["slots"]}
    assert start.isoformat()[:16] not in starts

    # Another client's overlapping request cannot be confirmed for the same notary
    overlap = start + timedelta(minutes=15)
    second_id, r2 = book_and_confirm(firm_a, firm_a.client2_user, firm_a.notary, overlap)
    assert r2.status_code == 409
    assert r2.data["error"]["code"] == "double_booking"
    assert appt_id in r2.data["error"]["details"]["conflicting_appointments"]
    assert Appointment.objects.get(pk=second_id).status == "requested"

    # ... but another notary is free → OK
    r3 = api(firm_a.assistant).patch(
        f"/api/appointments/{second_id}", {"action": "confirm", "notary": firm_a.notary2.pk, "fee": "50"}, format="json"
    )
    assert r3.status_code == 200 and r3.data["status"] == "confirmed"

    # Client got notified
    notes = api(firm_a.client_user).get("/api/notifications")
    assert any("confirmed" in n["title"].lower() for n in notes.data["results"])


# ---------------------------------------------------------------- A2
def test_scenario_2_notary_cannot_complete_without_identity_and_documents(firm_a):
    start = future_slot(days=2, hour=11)
    appt_id, r = book_and_confirm(firm_a, firm_a.client_user, firm_a.notary, start)
    assert r.status_code == 200
    r = api(firm_a.notary).post(
        "/api/notarial-acts",
        {"appointment": appt_id, "act_type": "affidavit", "parties": [{"name": "alpha Client One", "role": "signer"}]},
        format="json",
    )
    assert r.status_code == 201, r.content
    act_id = r.data["id"]

    # Pending identity check + no evidence → blocked, every missing item listed
    api(firm_a.assistant).post(
        "/api/identity-checks",
        {"client": firm_a.client.pk, "id_type": "passport", "id_number": "DEMO-ID-0002"},
        format="multipart",
    )
    r = api(firm_a.notary).post(f"/api/notarial-acts/{act_id}/complete")
    assert r.status_code == 409
    err = r.data["error"]
    assert err["code"] == "act_completion_blocked"
    codes = {m["code"] for m in err["details"]["missing"]}
    assert codes == {"identity_not_verified", "missing_required_documents"}
    missing_docs = next(m for m in err["details"]["missing"] if m["code"] == "missing_required_documents")
    assert set(missing_docs["categories"]) == {"identity", "original_document"}

    # A different notary (not assigned) is refused even when everything else is fine
    id_doc, orig_doc = verified_client_with_evidence(firm_a, firm_a.client)
    r = api(firm_a.notary).patch(f"/api/notarial-acts/{act_id}", {"evidence": [id_doc, orig_doc]}, format="json")
    assert r.status_code == 200, r.content
    r = api(firm_a.notary2).post(f"/api/notarial-acts/{act_id}/complete")
    assert r.status_code == 409
    assert [m["code"] for m in r.data["error"]["details"]["missing"]] == ["not_assigned_notary"]

    # Firm admin is not a notary
    r = api(firm_a.admin).post(f"/api/notarial-acts/{act_id}/complete")
    assert r.status_code == 409
    assert "not_authorized_notary" in [m["code"] for m in r.data["error"]["details"]["missing"]]

    # Assigned notary with verified ID + evidence → completes
    r = api(firm_a.notary).post(f"/api/notarial-acts/{act_id}/complete")
    assert r.status_code == 200, r.content
    assert r.data["status"] == "completed"
    assert r.data["journal_entry"]["reference"].startswith("NJ-")
    assert Appointment.objects.get(pk=appt_id).status == "completed"
    sig = api(firm_a.notary).get("/api/signature-records", {"act": act_id}).data["results"]
    assert len(sig) == 1 and sig[0]["is_demo"] is True and sig[0]["legally_compliant"] is False


def test_scenario_2b_expired_identity_blocks_completion(firm_a):
    id_doc, orig_doc = verified_client_with_evidence(firm_a, firm_a.client)
    check = firm_a.client.identity_checks.get()
    check.expires_at = check.reviewed_at - timedelta(days=1)  # expired
    check.save()
    r = api(firm_a.notary).post(
        "/api/notarial-acts",
        {
            "client": firm_a.client.pk,
            "service": firm_a.affidavit.pk,
            "act_type": "affidavit",
            "evidence": [id_doc, orig_doc],
        },
        format="json",
    )
    act_id = r.data["id"]
    r = api(firm_a.notary).post(f"/api/notarial-acts/{act_id}/complete")
    assert r.status_code == 409
    assert [m["code"] for m in r.data["error"]["details"]["missing"]] == ["identity_not_verified"]
    firm_a.client.refresh_from_db()
    assert firm_a.client.identification_status == "expired"


# ---------------------------------------------------------------- A3
def _completed_act(firm):
    id_doc, orig_doc = verified_client_with_evidence(firm, firm.client)
    r = api(firm.notary).post(
        "/api/notarial-acts",
        {
            "client": firm.client.pk,
            "service": firm.affidavit.pk,
            "act_type": "affidavit",
            "location": "Alpha HQ",
            "evidence": [id_doc, orig_doc],
        },
        format="json",
    )
    act_id = r.data["id"]
    r = api(firm.notary).post(f"/api/notarial-acts/{act_id}/complete")
    assert r.status_code == 200, r.content
    return act_id, r.data["journal_entry"]


def test_scenario_3_journal_entry_unique_and_immutable(firm_a):
    act_id, entry = _completed_act(firm_a)
    year = entry["reference"].split("-")[1]
    assert entry["reference"] == f"NJ-{year}-000001" and entry["sequence_number"] == 1

    # No API path edits or deletes journal entries
    assert (
        api(firm_a.notary).patch(f"/api/journal-entries/{entry['id']}", {"snapshot": {}}, format="json").status_code
        == 405
    )
    assert api(firm_a.admin).delete(f"/api/journal-entries/{entry['id']}").status_code == 405
    # Completed act itself is locked
    r = api(firm_a.notary).patch(f"/api/notarial-acts/{act_id}", {"location": "Elsewhere"}, format="json")
    assert r.status_code == 409 and r.data["error"]["code"] == "act_locked"

    # ORM guards
    obj = NotaryJournalEntry.objects.get(pk=entry["id"])
    obj.snapshot = {"tampered": True}
    with pytest.raises(ImmutableRecordError):
        obj.save()
    with pytest.raises(ImmutableRecordError):
        obj.delete()
    with pytest.raises(ImmutableRecordError):
        NotaryJournalEntry.objects.filter(pk=entry["id"]).update(snapshot={})

    # Database trigger (raw SQL bypassing Django)
    for sql in (
        "UPDATE notary_notaryjournalentry SET correction_reason = 'x' WHERE id = %s",
        "DELETE FROM notary_notaryjournalentry WHERE id = %s",
    ):
        with pytest.raises(DatabaseError, match="append-only"):
            with transaction.atomic(), connection.cursor() as cur:
                cur.execute(sql, [entry["id"]])

    # Corrections create a new, linked entry; history is preserved
    r = api(firm_a.notary).post(
        f"/api/notarial-acts/{act_id}/corrections",
        {"reason": "Typo in location", "changes": {"location": "Alpha HQ, Room 2"}},
        format="json",
    )
    assert r.status_code == 201, r.content
    assert r.data["entry_type"] == "correction" and r.data["supersedes"] == entry["id"]
    assert r.data["reference"] == f"NJ-{year}-000002"
    original = NotaryJournalEntry.objects.get(pk=entry["id"])
    assert original.snapshot["location"] == "Alpha HQ"
    assert r.data["snapshot"]["location"] == "Alpha HQ, Room 2"

    # Correction without reason is refused
    r = api(firm_a.notary).post(
        f"/api/notarial-acts/{act_id}/corrections", {"reason": "", "changes": {"a": 1}}, format="json"
    )
    assert r.status_code == 400 and r.data["error"]["code"] == "validation_error"

    refs = list(NotaryJournalEntry.objects.values_list("reference", flat=True))
    assert len(refs) == len(set(refs))


# ---------------------------------------------------------------- A4
def test_scenario_4_matter_lifecycle_with_tasks_versions_and_approvals(firm_a):
    law = api(firm_a.lawyer)
    r = law.post(
        "/api/matters",
        {
            "title": "Share purchase agreement",
            "category": "corporate",
            "client": firm_a.client.pk,
            "description": "DEMO matter",
        },
        format="json",
    )
    assert r.status_code == 201, r.content
    mid = r.data["id"]
    assert r.data["matter_number"].startswith("MAT-") and r.data["matter_number"].endswith("-0001")
    assert r.data["status"] == "intake"

    # Cannot open before conflict check / lawyer
    r = law.post(f"/api/matters/{mid}/open")
    assert r.status_code == 409
    assert {m["code"] for m in r.data["error"]["details"]["missing"]} == {"conflict_check_missing", "lawyer_missing"}

    # Opposing party matches another client → potential conflict → resolve
    law.post(
        "/api/matter-parties", {"matter": mid, "name": "alpha Client Two", "role": "opposing_party"}, format="json"
    )
    r = law.post(f"/api/matters/{mid}/conflict-check", {}, format="json")
    assert r.status_code == 201 and r.data["status"] == "potential_conflict"
    assert any(h["type"] == "client" for h in r.data["results"])
    check_id = r.data["id"]
    law.post(f"/api/matters/{mid}/assign-lawyer", {"lawyer": firm_a.lawyer.pk}, format="json")
    r = law.post(f"/api/matters/{mid}/open")
    assert r.status_code == 409 and r.data["error"]["details"]["missing"][0]["code"] == "conflict_unresolved"
    r = law.post(
        f"/api/conflict-checks/{check_id}/resolve", {"resolution_notes": "Different person; waiver."}, format="json"
    )
    assert r.status_code == 200 and r.data["status"] == "resolved"
    r = law.post(f"/api/matters/{mid}/open")
    assert r.status_code == 200 and r.data["status"] == "open"

    # Tasks (one needs review)
    r = law.post(
        f"/api/matters/{mid}/tasks",
        {
            "title": "Draft SPA",
            "priority": "high",
            "assignee": firm_a.lawyer.pk,
            "requires_review": True,
            "reviewer": firm_a.lawyer2.pk,
            "due_date": "2099-01-01",
        },
        format="json",
    )
    assert r.status_code == 201, r.content
    t1 = r.data["id"]
    r = law.post(
        f"/api/matters/{mid}/tasks",
        {"title": "File stamp duty", "priority": "low", "assignee": firm_a.assistant.pk},
        format="json",
    )
    t2 = r.data["id"]
    tasks = law.get(f"/api/matters/{mid}/tasks").data
    assert [t["id"] for t in tasks] == [t1, t2]  # high before low

    # Versioned files
    r = law.post(
        "/api/documents/upload",
        {
            "file": pdf_file("spa-v1.pdf"),
            "title": "SPA",
            "matter": mid,
            "category": "contract",
            "tags": "spa,draft",
            "folder": "Contracts",
        },
        format="multipart",
    )
    assert r.status_code == 201, r.content
    doc_id = r.data["id"]
    r = law.post(
        "/api/documents/upload",
        {
            "file": pdf_file("spa-v2.pdf", b"%PDF-1.4\nversion two\n%%EOF"),
            "document": doc_id,
            "change_note": "Client comments",
        },
        format="multipart",
    )
    assert r.status_code == 201 and r.data["current_version_number"] == 2
    versions = law.get(f"/api/documents/{doc_id}/versions").data
    assert [v["version_number"] for v in versions] == [2, 1]
    assert versions[0]["sha256"] != versions[1]["sha256"]

    # Approval requested from senior lawyer
    r = law.post(
        "/api/approvals",
        {"matter": mid, "document": doc_id, "title": "Approve final SPA", "approver": firm_a.lawyer2.pk},
        format="json",
    )
    assert r.status_code == 201
    approval_id = r.data["id"]

    # Closing is blocked while tasks are open and approvals pending
    r = law.post(f"/api/matters/{mid}/close", {"closure_notes": "Done"}, format="json")
    assert r.status_code == 409
    assert {m["code"] for m in r.data["error"]["details"]["missing"]} == {"open_tasks", "approvals_not_approved"}

    # Review flow: cannot mark done directly; submit → reviewer approves
    r = law.post(f"/api/tasks/{t1}/transition", {"status": "done"}, format="json")
    assert r.status_code == 409 and r.data["error"]["code"] == "review_required"
    assert law.post(f"/api/tasks/{t1}/transition", {"status": "in_review"}, format="json").status_code == 200
    assert law.post(f"/api/tasks/{t1}/review", {"decision": "approve"}, format="json").status_code == 403
    r = api(firm_a.lawyer2).post(f"/api/tasks/{t1}/review", {"decision": "approve", "comment": "Good"}, format="json")
    assert r.status_code == 200 and r.data["status"] == "done"
    assert (
        api(firm_a.assistant).post(f"/api/tasks/{t2}/transition", {"status": "done"}, format="json").status_code == 200
    )

    # Approver approves (requester cannot approve own request)
    assert law.post(f"/api/approvals/{approval_id}/approve", {}, format="json").status_code == 403
    r = api(firm_a.lawyer2).post(f"/api/approvals/{approval_id}/approve", {"comment": "OK"}, format="json")
    assert r.status_code == 200 and r.data["status"] == "approved"

    r = law.post(f"/api/matters/{mid}/close", {"closure_notes": "Completed and signed."}, format="json")
    assert r.status_code == 200 and r.data["status"] == "closed" and r.data["closed_at"]
    r = law.post(f"/api/matters/{mid}/archive")
    assert r.status_code == 200 and r.data["status"] == "archived"


# ---------------------------------------------------------------- A5
def test_scenario_5_other_tenant_cannot_see_clients_documents_matters_invoices(firm_a, firm_b):
    a = api(firm_a.lawyer)
    doc = a.post(
        "/api/documents/upload",
        {"file": pdf_file(), "title": "Alpha secret", "client": firm_a.client.pk},
        format="multipart",
    ).data["id"]
    matter = a.post("/api/matters", {"title": "Alpha matter", "client": firm_a.client.pk}, format="json").data["id"]
    inv = a.post(
        "/api/invoices", {"client": firm_a.client.pk, "lines": [{"service": firm_a.affidavit.pk}]}, format="json"
    ).data["id"]

    for user in (firm_b.admin, firm_b.lawyer, firm_b.notary, firm_b.assistant):
        b = api(user)
        for path, obj_id in (("clients", firm_a.client.pk), ("documents", doc), ("matters", matter), ("invoices", inv)):
            listing = b.get(f"/api/{path}")
            if listing.status_code == 200:
                ids = [x["id"] for x in listing.data["results"]]
                assert obj_id not in ids, (user.role_id, path)
            detail = b.get(f"/api/{path}/{obj_id}")
            assert detail.status_code in (403, 404), (user.role_id, path, detail.status_code)
            assert "error" in detail.data

    # Cross-tenant references are rejected on write as well
    r = api(firm_b.lawyer).post("/api/matters", {"title": "Steal", "client": firm_a.client.pk}, format="json")
    assert r.status_code == 400 and r.data["error"]["code"] == "validation_error"
    r = api(firm_b.lawyer).post("/api/documents/upload", {"file": pdf_file(), "document": doc}, format="multipart")
    assert r.status_code == 400
    # Beta client cannot see alpha client data either
    assert api(firm_b.client_user).get(f"/api/portal/invoices/{inv}").status_code == 404


# ---------------------------------------------------------------- A6
def test_scenario_6_invoice_from_services_paid_in_test_mode_in_reports(firm_a):
    staff = api(firm_a.lawyer)
    r = staff.post(
        "/api/invoices",
        {
            "client": firm_a.client.pk,
            "due_date": "2099-12-31",
            "lines": [
                {"service": firm_a.affidavit.pk, "quantity": "2", "discount_percent": "10"},  # 2x50 -10% +10% tax
                {"service": firm_a.certified_copy.pk},  # 20, 0% tax
                {"description": "Courier", "unit_price": "5.00", "tax_rate": "0"},
            ],
        },
        format="json",
    )
    assert r.status_code == 201, r.content
    inv = r.data
    assert inv["invoice_number"].startswith("INV-") and inv["status"] == "draft"
    assert Decimal(inv["subtotal"]) == Decimal("125.00")
    assert Decimal(inv["discount_total"]) == Decimal("10.00")
    assert Decimal(inv["tax_total"]) == Decimal("9.00")
    assert Decimal(inv["total"]) == Decimal("124.00")

    # Client cannot see drafts; cannot pay before issue
    assert api(firm_a.client_user).get(f"/api/portal/invoices/{inv['id']}").status_code == 404
    r = staff.post(f"/api/invoices/{inv['id']}/pay", {}, format="json")
    assert r.status_code == 409 and r.data["error"]["code"] == "invalid_transition"

    assert staff.post(f"/api/invoices/{inv['id']}/issue").data["status"] == "issued"

    # Client pays in test mode via portal
    r = api(firm_a.client_user).post(f"/api/portal/invoices/{inv['id']}/pay", {"method": "card_demo"}, format="json")
    assert r.status_code == 201, r.content
    assert (
        r.data["is_test_mode"] is True and r.data["provider"] == "DEMO" and r.data["receipt_number"].startswith("RCT-")
    )
    assert r.data["receipt_document"] is not None
    invoice = Invoice.objects.get(pk=inv["id"])
    assert invoice.status == "paid" and invoice.amount_paid == Decimal("124.00")
    receipt = Document.objects.get(pk=r.data["receipt_document"])
    assert receipt.visibility == "client_visible" and receipt.versions.get().mime_type == "application/pdf"

    # Reports
    rep = api(firm_a.admin).get("/api/reports/overview").data
    assert Decimal(rep["revenue"]["paid"]) == Decimal("124.00") and rep["revenue"]["test_mode"] is True

    # Partial refund → partially_paid, report shows refund
    r = api(firm_a.admin).post(
        f"/api/invoices/{inv['id']}/refund", {"amount": "24.00", "reason": "Goodwill"}, format="json"
    )
    assert r.status_code == 201 and r.data["kind"] == "refund"
    assert Invoice.objects.get(pk=inv["id"]).status == "partially_paid"
    rep = api(firm_a.admin).get("/api/reports/overview").data
    assert Decimal(rep["revenue"]["refunded"]) == Decimal("24.00") and Decimal(rep["revenue"]["net"]) == Decimal(
        "100.00"
    )


def test_scenario_6b_invoice_from_appointment(firm_a):
    appt_id, r = book_and_confirm(firm_a, firm_a.client_user, firm_a.notary, future_slot(days=4, hour=9))
    r = api(firm_a.assistant).post("/api/invoices", {"client": firm_a.client.pk, "appointment": appt_id}, format="json")
    assert r.status_code == 201, r.content
    assert Decimal(r.data["subtotal"]) == Decimal("55.00")  # confirmed fee
    assert Decimal(r.data["total"]) == Decimal("60.50")  # + 10% tax


# ---------------------------------------------------------------- A7
def test_scenario_7_client_sees_only_own_records(firm_a):
    me, other = api(firm_a.client_user), api(firm_a.client2_user)
    my_appt = me.post(
        "/api/portal/appointments",
        {
            "service": firm_a.affidavit.pk,
            "office": firm_a.office.pk,
            "start_at": future_slot(days=5, hour=9).isoformat(),
        },
        format="json",
    ).data["id"]
    other_appt = other.post(
        "/api/portal/appointments",
        {
            "service": firm_a.affidavit.pk,
            "office": firm_a.office.pk,
            "start_at": future_slot(days=5, hour=12).isoformat(),
        },
        format="json",
    ).data["id"]

    assert [a["id"] for a in me.get("/api/portal/appointments").data["results"]] == [my_appt]
    assert me.get(f"/api/portal/appointments/{other_appt}").status_code == 404
    assert [a["id"] for a in me.get("/api/appointments").data["results"]] == [my_appt]
    assert me.get(f"/api/appointments/{other_appt}").status_code == 404
    assert (
        me.patch(
            f"/api/appointments/{other_appt}", {"action": "cancel", "status_reason": "x"}, format="json"
        ).status_code
        == 404
    )
    assert me.get("/api/clients").data["count"] == 1  # only own profile

    # Files: staff-only and other client's documents are hidden
    staff = api(firm_a.lawyer)
    visible = staff.post(
        "/api/documents/upload",
        {"file": pdf_file(), "title": "Your certificate", "client": firm_a.client.pk, "visibility": "client_visible"},
        format="multipart",
    ).data["id"]
    staff.post(
        "/api/documents/upload",
        {"file": pdf_file(), "title": "Internal memo", "client": firm_a.client.pk, "visibility": "staff_only"},
        format="multipart",
    )
    staff.post(
        "/api/documents/upload",
        {"file": pdf_file(), "title": "Other's file", "client": firm_a.client2.pk, "visibility": "client_visible"},
        format="multipart",
    )
    titles = {d["title"] for d in me.get("/api/portal/documents").data["results"]}
    assert titles == {"Your certificate"}
    assert {d["title"] for d in me.get("/api/documents").data["results"]} == {"Your certificate"}
    assert me.get(f"/api/portal/documents/{visible}/download-url").status_code == 200

    # Messages: internal notes never reach the client
    staff.post("/api/messages", {"client": firm_a.client.pk, "body": "Your appointment is set."}, format="json")
    staff.post(
        "/api/messages",
        {"client": firm_a.client.pk, "body": "INTERNAL: check ID carefully", "is_internal": True},
        format="json",
    )
    staff.post("/api/messages", {"client": firm_a.client2.pk, "body": "Hello other client"}, format="json")
    bodies = [m["body"] for m in me.get("/api/portal/messages").data["results"]]
    assert bodies == ["Your appointment is set."]
    r = me.post("/api/portal/messages", {"body": "Thanks!"}, format="json")
    assert r.status_code == 201 and r.data["from_me"] is True
    assert me.get("/api/messages").status_code == 403  # staff endpoint

    # Status timeline only references own objects
    me.post(f"/api/portal/appointments/{my_appt}/cancel", {"status_reason": "Travel"}, format="json")
    events = me.get("/api/portal/timeline").data["events"]
    assert {e["action"] for e in events} >= {"appointment.requested", "appointment.cancelled"}
    assert all(e["object_id"] != str(other_appt) for e in events)


# ---------------------------------------------------------------- A8
def test_scenario_8_admin_filters_audit_events_and_exports_report(firm_a, firm_b):
    book_and_confirm(firm_a, firm_a.client_user, firm_a.notary, future_slot(days=6, hour=10))
    book_and_confirm(firm_b, firm_b.client_user, firm_b.notary, future_slot(days=6, hour=10))
    adm = api(firm_a.admin)

    r = adm.get("/api/audit-events", {"action": "appointment.confirmed"})
    assert r.status_code == 200 and r.data["count"] == 1
    ev = r.data["results"][0]
    assert ev["actor_email"] == firm_a.assistant.email and ev["object_type"] == "scheduling.Appointment"

    r = adm.get("/api/audit-events", {"actor": firm_a.client_user.email})
    assert r.data["count"] >= 1 and all(e["actor_email"] == firm_a.client_user.email for e in r.data["results"])
    assert (
        adm.get(
            "/api/audit-events",
            {
                "object_type": "scheduling.Appointment",
                "date_from": "2000-01-01T00:00:00Z",
                "date_to": "2000-01-02T00:00:00Z",
            },
        ).data["count"]
        == 0
    )
    # Tenant scoped: beta's events not visible
    assert all(e["tenant"] == firm_a.tenant.pk for e in adm.get("/api/audit-events").data["results"])

    # CSV exports
    r = adm.get("/api/audit-events/export", {"action": "appointment"})
    assert r.status_code == 200 and r["Content-Type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.content.decode())))
    assert rows[0][:3] == ["id", "created_at", "tenant_id"] and len(rows) >= 3
    r = adm.get("/api/reports/export")
    assert r.status_code == 200
    rows = list(csv.reader(io.StringIO(r.content.decode())))
    assert rows[0] == ["section", "metric", "value"]
    assert ["appointments", "confirmed", "1"] in rows

    # Non-admin staff cannot read the audit log
    assert api(firm_a.lawyer).get("/api/audit-events").status_code == 403


# ---------------------------------------------------------------- D75 hardening
def test_linked_old_verified_check_cannot_override_newer_rejected_one(firm_a):
    id_doc, orig_doc = verified_client_with_evidence(firm_a, firm_a.client)
    old_check = firm_a.client.identity_checks.get()
    # A newer check is submitted and rejected
    r = api(firm_a.assistant).post(
        "/api/identity-checks",
        {"client": firm_a.client.pk, "id_type": "passport", "id_number": "DEMO-ID-0777"},
        format="json",
    )
    api(firm_a.notary).post(
        f"/api/identity-checks/{r.data['id']}/review",
        {"decision": "reject", "rejection_reason": "Expired passport"},
        format="json",
    )
    r = api(firm_a.notary).post(
        "/api/notarial-acts",
        {
            "client": firm_a.client.pk,
            "service": firm_a.affidavit.pk,
            "act_type": "affidavit",
            "evidence": [id_doc, orig_doc],
            "identity_check": old_check.pk,
        },
        format="json",
    )
    assert r.status_code == 201, r.content
    r = api(firm_a.notary).post(f"/api/notarial-acts/{r.data['id']}/complete")
    assert r.status_code == 409
    assert [m["code"] for m in r.data["error"]["details"]["missing"]] == ["identity_not_verified"]
    assert "rejected" in r.data["error"]["details"]["missing"][0]["message"]


def test_only_firm_admin_can_reassign_act_notary(firm_a):
    act = (
        api(firm_a.notary)
        .post(
            "/api/notarial-acts",
            {"client": firm_a.client.pk, "service": firm_a.affidavit.pk, "act_type": "affidavit"},
            format="json",
        )
        .data["id"]
    )
    # Another notary cannot take the act over
    r = api(firm_a.notary2).patch(f"/api/notarial-acts/{act}", {"notary": firm_a.notary2.pk}, format="json")
    assert r.status_code == 403
    # Firm admin can, and it is audited
    r = api(firm_a.admin).patch(f"/api/notarial-acts/{act}", {"notary": firm_a.notary2.pk}, format="json")
    assert r.status_code == 200 and r.data["notary"] == firm_a.notary2.pk
    from audit.models import AuditEvent

    ev = AuditEvent.objects.get(action="notarial_act.notary_reassigned", object_id=str(act))
    assert ev.metadata == {"from": firm_a.notary.pk, "to": firm_a.notary2.pk}
    # Other edits by the assigned notary still work
    r = api(firm_a.notary2).patch(f"/api/notarial-acts/{act}", {"location": "Room 3"}, format="json")
    assert r.status_code == 200
