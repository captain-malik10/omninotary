# OmniNotary & Legal Services — OmniTeckno Full-Stack Developer Challenge (Project 17)

A secure, multi-tenant platform for notary offices, law firms and their clients. It covers appointments, identity checks,
documents and templates, notarial acts with an append-only journal, legal matters (conflict checks, tasks, deadlines,
approvals), invoicing and payments in test mode, a client portal with secure messaging, reports, and a full audit trail.

> **Assessment build:** every external integration is a clearly labelled **mock** (identity verification, SMS, payments,
> e-signature). **No legal validity is claimed** for any notarization, signature or document.

[![tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)

## Architecture

```mermaid
flowchart LR
    U[Browser<br/>React SPA] -->|HTTPS| N[Nginx<br/>TLS · security headers · gzip]
    N -->|/ → frontend/dist<br/>SPA fallback| S[(Static build)]
    N -->|/static/| ST[(Django static)]
    N -->|/api/ · /admin/<br/>unix socket| G[Gunicorn]
    G --> D[Django 5.2 + DRF<br/>services · tenant mixin · JWT]
    D --> P[(PostgreSQL<br/>btree_gist · exclusion constraint<br/>journal triggers)]
    D --> M[(Private media<br/>signed 5-min links only)]
    D -.mock adapters.-> X[Identity · SMS · Payment · e-Signature<br/>DEMO / TEST MODE]
    T[systemd timer] -->|hourly| R[send_reminders]
```

| Layer | Technology |
|-------|-----------|
| Frontend | React 18 + TypeScript + Vite 6, Tailwind v4 (OmniTeckno brand tokens), react-router, TanStack Query, axios, react-hook-form + zod, recharts, lucide, sonner; self-hosted Inter/Poppins |
| API | Python 3.13, Django 5.2 LTS, Django REST Framework, simplejwt (+ blacklist), drf-spectacular, django-filter, django-cors-headers, django-environ |
| Database | PostgreSQL 16/18 (ArrayField, GIN index, `btree_gist` exclusion constraint, PL/pgSQL triggers) |
| Documents | ReportLab (watermarked PDFs), sha256-hashed immutable versions |
| Tests / CI | pytest + pytest-django on real PostgreSQL, GitHub Actions |
| Deployment | Ubuntu 24.04, Nginx, Gunicorn (systemd), Let's Encrypt (certbot), DuckDNS |

Repository layout: `backend/` (Django), `frontend/` (React, upcoming), `deploy/` (nginx, gunicorn, systemd, scripts),
`docs/`. Conventions and architecture rules are in [CLAUDE.md](CLAUDE.md), and all decisions are in [docs/DECISIONS.md](docs/DECISIONS.md).

## Features mapped to the brief

| Brief section | Implementation |
|---------------|----------------|
| Authentication & tenancy | JWT login/refresh/logout (blacklist), client self-registration by firm slug, invitations, password reset, 6 roles, shared-schema tenancy |
| Client intake & profiles | Individual and business clients, contacts, consents, identification status synced from the latest identity check, linked matters |
| Appointments & calendar | Availability windows, free-slot search, booking (staff, portal, public form), transition map (confirm, reschedule, cancel, reject, return for evidence), double-booking protection, hourly reminders |
| Notary service catalog | Affidavit, acknowledgment, certified copy, witnessing, plus configurable local types with price, tax, duration, required documents and modes |
| Identity verification | Evidence upload, masked ID numbers, review (verify/reject with reason), reviewer and time, expiry from jurisdiction settings, demo simulation |
| Document management | Validated upload (type, magic bytes, 10 MB), tags, folders, search, immutable versions with sha256, inline preview and download via 5-minute signed URLs, sensitive-file rules |
| Notarial act journal | Sequential `NJ-YYYY-000001` per firm, act type, parties, timestamps, location, notary, evidence snapshot, correction entries, DB-level immutability |
| Templates | `{{field}}` placeholders, render, review/approval, final PDF export watermarked "DEMO — not a legally valid notarization" |
| Signature / seal records | Demo e-signature vs wet-ink and seal metadata; `legally_compliant` is false by default and enforced by a DB constraint for demo signatures |
| Legal matters | `MAT-YYYY-0001`, category, client, responsible lawyer, team, notes, intake → conflict check → open → review → close → archive |
| Conflicts & deadlines | Conflict search across clients and parties, resolution notes, deadlines with reminders |
| Tasks & workflow | Assignment, priority (urgent > high > medium > low), due dates, comments, review step, restricted tasks |
| Fees, invoices & payments | `INV-YYYY-0001`, server-side discounts and tax, issue, pay (test mode), receipts (PDF), partial payments, refunds, void |
| Client portal & communication | `/api/portal/*`: bookings, matters, invoices plus payment, downloads, requested uploads, secure messages (internal notes hidden), notifications, status timeline |
| Reports & dashboards | `/api/reports/overview` (appointments, pending verifications, matters, revenue, overdue tasks, notarial volume, workload, alerts) plus CSV export; revenue only for admins and lawyers |
| Security & audit | Object-level and tenant permissions, throttling, structured errors, audit log with filters and CSV export, HTTPS deployment, backups |

Acceptance scenarios A1–A8 from §9 are automated tests (`backend/tests/test_scenarios.py`). Full traceability: [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

## Security & tenant isolation
- **Reads:** every queryset is filtered by the user's tenant (`TenantScopedViewSetMixin`), and clients only see their own records.
- **Writes:** serializers reject foreign keys that belong to another firm (`TenantModelSerializer`).
- **Permissions:** role classes (`IsFirmAdmin`, `IsNotary`, `IsLawyer`, `IsStaff`, `IsClient`, `HasAnyRole`) are set per action, with object-level tenant checks.
- **Business rules:** blocked actions return 409 with **every** missing item. For example, completing an act needs a verified, unexpired identity, the assigned notary and every required document.
- **Database guarantees:** an exclusion constraint prevents double-booking, and a trigger makes the notary journal append-only.
- **Files:** uploads are checked against the real content, media is never public, and download links expire after 5 minutes and re-check permissions.
- **Platform:** JWT with refresh rotation and blacklist, throttling (stricter on login and public forms), a structured error format `{"error": {"code", "message", "details"}}`, secure cookies and HSTS in production, CSP and security headers in Nginx, and an audit event for every state change.

## Run locally (Windows / PowerShell)
```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env                      # then set SECRET_KEY
powershell -ExecutionPolicy Bypass -File scripts\setup_db.ps1   # creates role/db/btree_gist, writes DB_PASSWORD, migrates
.\.venv\Scripts\python.exe manage.py seed_demo   # synthetic demo data
.\.venv\Scripts\python.exe manage.py runserver   # http://127.0.0.1:8000/api/docs/
```
On Linux/macOS, use `python3 -m venv .venv`, create the database as in `deploy/scripts/setup_server.sh` (step 5), and run `python manage.py migrate`.

**Frontend** (Node 20+; a second terminal, with the backend running on :8000):
```powershell
cd frontend
npm install
npm run dev          # http://localhost:5173 — /api is proxied to http://127.0.0.1:8000
npm run typecheck    # tsc --noEmit (strict)
npm run build        # production build → frontend/dist (served by Nginx in deployment)
```

| Route | Screen (PDF §4) | Who |
|-------|-----------------|-----|
| `/`, `/f/:slug` | Public home, service directory, appointment request form (free slots) | anyone |
| `/login`, `/register`, `/accept-invite`, `/forgot-password` | Branded auth | anyone |
| `/dashboard` | Firm admin dashboard: workload, revenue (TEST MODE), alerts, charts, CSV | staff (revenue: admin/lawyer) |
| `/notary` | Notary workbench: requests & actions, ID-check queue, acts (complete with blocked-action alert), journal, document review | notary, admin, assistant (no acts) |
| `/lawyer`, `/matters/:id`, `/lawyer/reviews` | Lawyer workbench: matters with tabs (parties, conflicts, tasks, deadlines, documents & versions, approvals, messages, invoices) | lawyer, admin, assistant |
| `/calendar` | Week calendar per notary, coloured by status | staff |
| `/clients` | Intake, client list/detail with ID status, consents, linked matters | staff |
| `/templates` | Template editor: fields, draft render, review/approval, final PDF export | staff |
| `/invoices` | Invoices from services with discount/tax, issue, pay (test mode), refund | staff |
| `/reports` | Reports & audit log (filters, CSV) | firm admin |
| `/settings` | Profile, users & invitations, offices, services/pricing, availability, jurisdiction JSON | staff |
| `/platform/tenants` | Tenants and plans | platform admin |
| `/portal/*` | Client portal: overview timeline, bookings, identity, matters, documents & requested uploads, invoices (Pay TEST MODE, receipts), messages | client |

## Demo accounts
Every demo account uses the password **`Demo@12345`**. The two tenants are *Benadir Notary & Law Chambers* and *Horizon Legal Partners*. Accounts and the video click paths (Story A: notary, Story B: legal) are in
**[docs/DEMO_ACCOUNTS.md](docs/DEMO_ACCOUNTS.md)**. Reset with `manage.py reset_demo --yes --reseed` (needs `ALLOW_DEMO_RESET=True`).

## Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest        # 41 tests, real PostgreSQL (rollback transactions only)
```
- **Coverage:** scenarios A1–A8, authentication and error format, tenant isolation, role permissions, upload limits, journal immutability at database level, the exclusion constraint, signed-URL expiry, reminders, the public endpoints, revenue visibility and demo seed/reset.
- **CI:** [.github/workflows/tests.yml](.github/workflows/tests.yml) runs on every push against PostgreSQL 16.

## API documentation
- **Swagger UI:** `/api/docs/` (schema at `/api/schema/`). An exported copy is at [docs/openapi.yaml](docs/openapi.yaml).
- **Postman:** import [docs/postman_collection.json](docs/postman_collection.json), set `{{baseUrl}}` and run **Auth → Login**. The token is stored automatically, and the collection includes every PDF §6 path.

## Deployment
See **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**. It covers an Ubuntu 24.04 VPS, a DuckDNS domain, one idempotent `deploy/scripts/setup_server.sh`, Let's Encrypt, updates, backups and restore, and troubleshooting.
The database design (ER diagram, constraint, trigger) is in **[docs/DATABASE.md](docs/DATABASE.md)**.

## Limitations & mock integrations
- **Identity verification:** simulated by `DemoIdentityAdapter`, which accepts only synthetic `DEMO-ID-*` numbers. Manual review is the real workflow. Only masked ID numbers are stored.
- **SMS:** `DemoSMSAdapter` only logs. Notifications are flagged `is_demo` and the channel `sms_demo`.
- **Payments:** `DemoPaymentAdapter` runs in **test mode**, so no money moves. Every payment has `provider="DEMO"` and `is_test_mode=true`, and receipts are watermarked.
- **E-signature and remote notarization:** `DemoESignatureAdapter` only produces a reference. `remote_demo` mode is **not** remote online notarization. Signature records are `legally_compliant=false`.
- **No legal validity is claimed:** generated PDFs carry "DEMO — not a legally valid notarization". Jurisdiction rules (retention, e-signature recognition, ID validity) are configurable in `Tenant.jurisdiction_settings`.
- **Email:** console backend; reset and invitation links are printed to the log.
- **Incomplete / honest status:**
  - **No live deployment yet.** The deployment files are ready (`docs/DEPLOYMENT.md`) but have not been run on a VPS, so there is no public URL, screenshots or demo video yet.
  - **Frontend testing:** the frontend passes strict typecheck and production build, and every endpoint each main screen calls was verified against the running API for notary, lawyer, firm admin, client and platform admin, including Stories A and B end-to-end. There are no automated browser (E2E) tests or visual regression tests.
  - **UI scope:** P6 screens (calendar, templates, invoices, reports, settings, tenants) are functional but intentionally minimal. There's no drag-and-drop calendar, no rich-text template editor, no in-app PDF viewer (preview opens the signed URL in a new tab), and no live polling except the notification badge (30 s).
  - **Email:** reset and invitation links are printed to the server console (console email backend).
  - **Bundle:** a single ~1 MB JS bundle (≈290 KB gzip). Route-level code splitting was not done.
- **Demo data** is fully synthetic. No real people, national IDs or legal documents are included.

## Screenshots
*Placeholder — screenshots will be added after deployment. Branding sources: [docs/BRANDING.md](docs/BRANDING.md).*

| Screen | Image |
|--------|-------|
| Public service directory & request form | _todo_ |
| Firm admin dashboard | _todo_ |
| Notary workbench | _todo_ |
| Lawyer workbench | _todo_ |
| Client portal | _todo_ |
