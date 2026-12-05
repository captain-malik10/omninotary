"""Generate docs/postman_collection.json (Postman v2.1). Run: python scripts/make_postman.py"""

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "docs" / "postman_collection.json"


def req(name, method, path, body=None, desc="", form=None, query=None, auth=True):
    url_path = [p for p in path.strip("/").split("/")]
    r = {
        "name": name,
        "request": {
            "method": method,
            "header": [{"key": "Content-Type", "value": "application/json"}] if body is not None else [],
            "url": {
                "raw": "{{baseUrl}}/"
                + path.strip("/")
                + (("?" + "&".join(f"{k}={v}" for k, v in query.items())) if query else ""),
                "host": ["{{baseUrl}}"],
                "path": url_path,
                **({"query": [{"key": k, "value": v} for k, v in query.items()]} if query else {}),
            },
            "description": desc,
        },
    }
    if body is not None:
        r["request"]["body"] = {
            "mode": "raw",
            "raw": json.dumps(body, indent=2),
            "options": {"raw": {"language": "json"}},
        }
    if form is not None:
        r["request"]["body"] = {"mode": "formdata", "formdata": form}
    if not auth:
        r["request"]["auth"] = {"type": "noauth"}
    return r


LOGIN_TEST = [
    "pm.test('login ok', () => pm.response.to.have.status(200));",
    "const data = pm.response.json();",
    "pm.collectionVariables.set('accessToken', data.access);",
    "pm.collectionVariables.set('refreshToken', data.refresh);",
]

auth_folder = {
    "name": "Auth",
    "item": [
        {
            **req(
                "Login (stores token)",
                "POST",
                "/api/auth/login",
                {"email": "{{email}}", "password": "{{password}}"},
                "PDF §6 POST /api/auth/login. The test script stores the access token in {{accessToken}}.",
                auth=False,
            ),
            "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": LOGIN_TEST}}],
        },
        req("Me", "GET", "/api/auth/me"),
        req("Refresh token", "POST", "/api/auth/refresh", {"refresh": "{{refreshToken}}"}, auth=False),
        req("Logout (blacklist refresh)", "POST", "/api/auth/logout", {"refresh": "{{refreshToken}}"}),
        req(
            "Register client (tenant slug)",
            "POST",
            "/api/auth/register",
            {
                "tenant_slug": "benadir",
                "email": "new.client@example.com",
                "full_name": "New Demo Client",
                "password": "Demo@12345!x",
            },
            auth=False,
        ),
    ],
}

pdf6 = {
    "name": "PDF §6 contract",
    "item": [
        req("GET clients", "GET", "/api/clients", query={"search": "Demo"}),
        req(
            "POST clients",
            "POST",
            "/api/clients",
            {
                "client_type": "individual",
                "full_name": "Postman Demo Person",
                "email": "postman.person@example.com",
                "phone": "+252600000099",
            },
        ),
        req("GET appointments", "GET", "/api/appointments", query={"status": "confirmed"}),
        req(
            "POST appointments",
            "POST",
            "/api/appointments",
            {
                "client": "{{clientId}}",
                "service": "{{serviceId}}",
                "office": "{{officeId}}",
                "start_at": "2026-12-20T09:00:00+03:00",
                "mode": "in_person",
                "notes": "Booked from Postman",
            },
        ),
        req(
            "PATCH appointments/{id} — confirm",
            "PATCH",
            "/api/appointments/{{appointmentId}}",
            {"action": "confirm", "notary": "{{notaryId}}", "fee": "25.00"},
            "Transitions: confirm | reschedule | cancel | reject | return_for_evidence (status_reason required except confirm).",
        ),
        req(
            "POST identity-checks/{id}/review",
            "POST",
            "/api/identity-checks/{{identityCheckId}}/review",
            {"decision": "verify"},
            "decision: verify | reject (rejection_reason) | simulate (demo adapter)",
        ),
        req("GET notarial-acts", "GET", "/api/notarial-acts", query={"status": "in_progress"}),
        req(
            "POST notarial-acts",
            "POST",
            "/api/notarial-acts",
            {
                "appointment": "{{appointmentId}}",
                "act_type": "affidavit",
                "parties": [{"name": "Demo Client A", "role": "deponent"}],
            },
        ),
        req(
            "POST notarial-acts/{id}/complete",
            "POST",
            "/api/notarial-acts/{{actId}}/complete",
            None,
            "409 act_completion_blocked lists every missing item; 200 returns the NJ journal entry.",
        ),
        req("GET matters", "GET", "/api/matters"),
        req(
            "POST matters",
            "POST",
            "/api/matters",
            {"title": "Postman demo matter", "category": "corporate", "client": "{{clientId}}"},
        ),
        req("GET matters/{id}/tasks", "GET", "/api/matters/{{matterId}}/tasks"),
        req(
            "POST matters/{id}/tasks",
            "POST",
            "/api/matters/{{matterId}}/tasks",
            {"title": "Draft engagement letter", "priority": "high", "due_date": "2026-12-31"},
        ),
        req(
            "POST documents/upload",
            "POST",
            "/api/documents/upload",
            None,
            "multipart: file (pdf/png/jpg/jpeg/docx ≤10 MB). Pass document=<id> to add a new version.",
            form=[
                {"key": "file", "type": "file", "src": ""},
                {"key": "title", "value": "Postman upload", "type": "text"},
                {"key": "category", "value": "original_document", "type": "text"},
                {"key": "client", "value": "{{clientId}}", "type": "text"},
                {"key": "tags", "value": "demo,postman", "type": "text"},
            ],
        ),
        req("GET documents/{id}/versions", "GET", "/api/documents/{{documentId}}/versions"),
        req("GET invoices", "GET", "/api/invoices"),
        req(
            "POST invoices",
            "POST",
            "/api/invoices",
            {
                "client": "{{clientId}}",
                "due_date": "2026-12-31",
                "lines": [{"service": "{{serviceId}}", "quantity": "1", "discount_percent": "0"}],
            },
        ),
        req(
            "GET reports/overview",
            "GET",
            "/api/reports/overview",
            query={"date_from": "2026-11-01", "date_to": "2026-12-31"},
        ),
    ],
}

more = {
    "name": "Workflows & extras",
    "item": [
        req(
            "Document signed download URL",
            "GET",
            "/api/documents/{{documentId}}/download-url",
            query={"disposition": "inline"},
        ),
        req("Matter conflict check", "POST", "/api/matters/{{matterId}}/conflict-check", {"extra_terms": []}),
        req("Matter open", "POST", "/api/matters/{{matterId}}/open"),
        req("Matter close", "POST", "/api/matters/{{matterId}}/close", {"closure_notes": "Done"}),
        req("Invoice issue", "POST", "/api/invoices/{{invoiceId}}/issue"),
        req("Invoice pay (test mode)", "POST", "/api/invoices/{{invoiceId}}/pay", {"method": "card_demo"}),
        req("Journal entries", "GET", "/api/journal-entries"),
        req("Audit events (filtered)", "GET", "/api/audit-events", query={"action": "appointment"}),
        req("Audit export CSV", "GET", "/api/audit-events/export"),
        req("Reports export CSV", "GET", "/api/reports/export"),
        req("Public services directory", "GET", "/api/public/benadir/services", auth=False),
        req("Portal timeline (client)", "GET", "/api/portal/timeline"),
    ],
}

collection = {
    "info": {
        "name": "OmniNotary & Legal Services API",
        "description": "OmniTeckno Project 17. Run 'Auth / Login' first; the token is stored automatically. "
        "All data is synthetic (password for demo accounts: Demo@12345). Mock integrations are "
        "labelled DEMO / TEST MODE; no legal validity is claimed.",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "{{accessToken}}", "type": "string"}]},
    "variable": [
        {"key": "baseUrl", "value": "http://127.0.0.1:8000"},
        {"key": "email", "value": "admin@benadir.example.com"},
        {"key": "password", "value": "Demo@12345"},
        {"key": "accessToken", "value": ""},
        {"key": "refreshToken", "value": ""},
        *[
            {"key": k, "value": "1"}
            for k in (
                "clientId",
                "serviceId",
                "officeId",
                "notaryId",
                "appointmentId",
                "identityCheckId",
                "actId",
                "matterId",
                "documentId",
                "invoiceId",
            )
        ],
    ],
    "item": [auth_folder, pdf6, more],
}

OUT.write_text(json.dumps(collection, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"wrote {OUT}")
