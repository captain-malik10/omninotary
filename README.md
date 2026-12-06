# OmniNotary & Legal Services — OmniTeckno Full-Stack Developer Challenge (Project 17)

## Live demo
- **App:** https://omninotary.codebymalik.workers.dev
- **API docs (Swagger):** https://omninotary.codebymalik.workers.dev/api/docs/
- **Demo accounts:** all listed in [docs/DEMO_ACCOUNTS.md](docs/DEMO_ACCOUNTS.md), and every account uses the password **`Demo@12345`**. Examples:

| Role | Email |
|------|-------|
| Firm admin | `admin@benadir.example.com` |
| Notary | `notary1@benadir.example.com` |
| Lawyer | `lawyer1@benadir.example.com` |
| Client | `client.d@benadir.example.com` |

> **The site is kept awake about 21 hours a day.** A Cloudflare cron pings it every 10 minutes, except 02:00–04:59 UTC (05:00–07:59 in Mogadishu/Nairobi, evening in the US). Within that window, the first load may take about 1 minute while the free hosting wakes up. All data is synthetic and every integration is a demo or test mode.

Hosting: Cloudflare Worker (app + `/api` proxy) → Render (Django API) → Supabase PostgreSQL. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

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
| Tests / CI | pytest + pytest-django on real PostgreSQL (59, 89% coverage), Playwright E2E + axe in Chromium (10), ruff, ESLint, GitHub Actions |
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
- **Sensitive matters:** a matter flagged sensitive, with its documents, tasks, comments, deadlines, parties, approvals and messages, is visible only to the responsible lawyer, the matter team and firm admins (`matters/access.py`).
- **Real client IP:** throttles and the audit log use `core/net.py::client_ip`, which trusts `X-Forwarded-For` only from the local Nginx (`TRUSTED_PROXIES`), and Nginx overwrites that header. A forged header cannot bypass the login rate limit or fake the audit IP.
- **Jurisdiction rules:** remote (demo) appointments are refused with 409 unless `jurisdiction_settings.remote_notarization_allowed` is true.
- **Business rules:** blocked actions return 409 with **every** missing item. For example, completing an act needs the client's **latest** identity check to be verified and unexpired, the assigned notary (only a firm admin can reassign it) and every required document.
- **Database guarantees:** an exclusion constraint prevents double-booking, and a trigger makes the notary journal append-only.
- **Files:** uploads are checked against the real content, media is never public, and download links expire after 5 minutes and re-check permissions.
- **Platform:** JWT with refresh-token rotation and blacklist (a rotated token cannot be reused; the SPA refreshes single-flight and keeps the short-lived access token across reloads), throttling (stricter on login and public forms), a structured error format `{"error": {"code", "message", "details"}}`, secure cookies and HSTS in production, CSP and security headers in Nginx, and an audit event for every state change.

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
**Backend** (pytest-django on real PostgreSQL, rollback transactions only):
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest        # 59 tests
.\.venv\Scripts\python.exe -m pytest --cov --cov-report=term   # coverage
```
- **Coverage:** **89%** of backend statements (pytest-cov; migrations, tests and scripts excluded).
- **Query budgets:** `tests/test_performance.py` asserts the 6 main list endpoints use a constant number of SQL queries (no N+1).
- **Coverage:** scenarios A1–A8, authentication and error format, tenant isolation, role permissions, upload limits, journal immutability at database level, the exclusion constraint, signed-URL expiry, reminders, the public endpoints, revenue visibility, demo seed/reset and email (locmem backend).

**End-to-end** (Playwright, Chromium; `frontend/e2e/`, 10 tests):
```powershell
cd frontend
npx playwright install chromium   # once
npm run test:e2e                  # starts (or reuses) Django on :8000 and Vite on :5173
```
- The suite reseeds the demo data before and after the run (`reset_demo --yes --reseed`, against `backend/.env`).
- It covers:
  - login for each role and its home screen;
  - **Story A** (blocked completion → verify ID → upload original → complete with an NJ reference);
  - **Story B** (close blocked → review and approval by lawyer2 → close);
  - a cross-user update (the assistant confirms, the client portal shows it confirmed);
  - tenant isolation, including the not-found page for another firm's matter;
  - a portal payment in test mode with the signed receipt PDF;
  - no horizontal overflow at 390px and 768px;
  - reloads (including during boot) keep the user signed in with refresh rotation on;
  - **accessibility:** axe-core (WCAG 2.1 A/AA) on login, public directory, dashboard, notary and lawyer workbenches and client portal: 0 serious/critical violations.
- Screenshots go to [docs/screenshots/e2e/](docs/screenshots/e2e/).
- **Reusing your own servers:** start Django with `THROTTLE_LOGIN=1000/min`, because the suite signs in many times.
- **Other ports or another database:** set `E2E_API_PORT` / `E2E_WEB_PORT` and `ENV_FILE`.

**CI:** [.github/workflows/tests.yml](.github/workflows/tests.yml) runs the backend suite on every push against PostgreSQL 16. It also has an `e2e` job (full stack plus Chromium), currently non-blocking until it has run green on GitHub.

## Code quality
- **Backend:** `ruff check .` and `ruff format --check .` (config in `backend/pyproject.toml`). Coverage is measured with `pytest --cov`.
- **Frontend:**
  - `npm run lint` runs ESLint (typescript-eslint and react-hooks) with zero warnings allowed; `npm run typecheck` runs strict TypeScript.
  - Each screen is loaded on demand (route-level code splitting), so the main bundle is **376 kB** (≈120 kB gzip), down from 1,032 kB.
  - A global error boundary shows a branded "Something went wrong" page with a retry button.
- **API schema:** `manage.py spectacular --validate` reports 0 errors and 0 warnings.
- **CI:** all of the above runs in `.github/workflows/tests.yml`.

## Live updates
- **No websockets.** TanStack Query refetches on window focus and polls every **20 s** for appointments, the calendar, the notary and lawyer workbenches, ID checks, the dashboard, notifications and the client portal. Polling pauses while the browser tab is hidden.
- **After any action** (confirm, verify, complete, approve, pay, send message) every API query is invalidated, so the acting user sees the change immediately.
- **Indicator:** workbench, calendar, dashboard and portal headers show *Updated just now / x s ago*.

## Email
- **Default:** the console backend, so emails appear in the server log.
- **Real delivery:** set these in `backend/.env` (see `.env.example`; never commit credentials):
  ```
  EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
  EMAIL_HOST=smtp.gmail.com
  EMAIL_PORT=587
  EMAIL_USE_TLS=True
  EMAIL_HOST_USER=you@gmail.com
  EMAIL_HOST_PASSWORD=<16-char Gmail app password>
  DEFAULT_FROM_EMAIL="OmniNotary <you@gmail.com>"
  ```
  Check it with `python manage.py send_test_email you@example.com`.
- **What is sent:** branded HTML and plain-text emails for invitations, password reset, appointment confirmed, rescheduled, cancelled, declined or returned for evidence, and appointment/deadline reminders. Reminders also still go through the demo SMS adapter.
- **Failures:** a delivery failure is logged and never blocks the workflow.

## API documentation
- **Swagger UI:** `/api/docs/` (schema at `/api/schema/`). An exported copy is at [docs/openapi.yaml](docs/openapi.yaml).
- **Postman:** import [docs/postman_collection.json](docs/postman_collection.json), set `{{baseUrl}}` and run **Auth → Login**. The token is stored automatically, and the collection includes every PDF §6 path.

## Deployment
See **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**. It covers three options:
- **Free and permanent:** Supabase PostgreSQL, the Render API (`render.yaml`) and a Cloudflare Worker (`frontend/wrangler.toml`) that serves the React app and proxies `/api` on one origin.
- **Ubuntu 24.04 VPS:** a DuckDNS domain, one idempotent `deploy/scripts/setup_server.sh`, Let's Encrypt, updates, backups and restore, and troubleshooting.
- **Temporary demo** from a Windows PC through a Cloudflare quick tunnel.
The database design (ER diagram, constraint, trigger) is in **[docs/DATABASE.md](docs/DATABASE.md)**.

## Limitations & mock integrations
- **Identity verification:** simulated by `DemoIdentityAdapter`, which accepts only synthetic `DEMO-ID-*` numbers. Manual review is the real workflow. Only masked ID numbers are stored.
- **SMS:** `DemoSMSAdapter` only logs. Notifications are flagged `is_demo` and the channel `sms_demo`.
- **Payments:** `DemoPaymentAdapter` runs in **test mode**, so no money moves. Every payment has `provider="DEMO"` and `is_test_mode=true`, and receipts are watermarked.
- **E-signature and remote notarization:** `DemoESignatureAdapter` only produces a reference. `remote_demo` mode is **not** remote online notarization. Signature records are `legally_compliant=false`.
- **No legal validity is claimed:** generated PDFs carry "DEMO — not a legally valid notarization". Jurisdiction rules (retention, e-signature recognition, ID validity) are configurable in `Tenant.jurisdiction_settings`.
- **Email:** console backend by default; SMTP is configurable from `.env` (see *Email* above).
- **Incomplete / honest status:**
  - **Live VPS deployment is not online.** All configuration and the step-by-step guide are included (`deploy/`, `docs/DEPLOYMENT.md`). The free Render + Supabase + Cloudflare setup **is live** (see *Live demo* at the top); the Render service sleeps when idle (first request about 1 minute).
  - **The demo video is not committed.** `scripts/record_demo_video.cjs` records it from a running instance.
  - **Browser tests are a focused suite** (10 Playwright tests: key journeys, session, responsive layout, accessibility), not exhaustive UI coverage. The CI `e2e` job is non-blocking until it has run green on GitHub.
  - **UI scope:** P6 screens (calendar, templates, invoices, reports, settings, tenants) are functional but intentionally minimal. There's no drag-and-drop calendar, no rich-text template editor, no in-app PDF viewer (preview opens the signed URL in a new tab), and live updates use 20 s polling, not push.
- **Demo data** is fully synthetic. No real people, national IDs or legal documents are included.

## Screenshots
Captured automatically by the Playwright suite (`npm run test:e2e`) from the seeded demo data. Branding sources: [docs/BRANDING.md](docs/BRANDING.md).

| Firm admin dashboard | Story A — completion blocked |
|---|---|
| ![Firm admin dashboard](docs/screenshots/e2e/01-firm-admin-dashboard.png) | ![Story A blocked](docs/screenshots/e2e/02-story-a-blocked.png) |
| **Story A — act completed (NJ reference, DEMO e-signature)** | **Story B — close blocked** |
| ![Story A completed](docs/screenshots/e2e/02-story-a-completed.png) | ![Story B close blocked](docs/screenshots/e2e/03-story-b-close-blocked.png) |
| **Story B — reviews & approvals** | **Story B — matter closed** |
| ![Reviews approved](docs/screenshots/e2e/03-story-b-reviews-approved.png) | ![Matter closed](docs/screenshots/e2e/03-story-b-closed.png) |
| **Client portal — booking confirmed** | **Client portal — paid in TEST MODE** |
| ![Client sees confirmed](docs/screenshots/e2e/04-client-sees-confirmed.png) | ![Portal paid](docs/screenshots/e2e/06-portal-paid-receipt.png) |
| **Tenant isolation — other firm's matter** | **Platform admin — tenants** |
| ![Isolation](docs/screenshots/e2e/05-tenant-isolation-not-found.png) | ![Tenants](docs/screenshots/e2e/01-platform-admin-tenants.png) |
| **Mobile (390px) — navigation drawer** | **Tablet (768px) — lawyer workbench** |
| ![Mobile drawer](docs/screenshots/e2e/07-mobile-drawer.png) | ![Tablet lawyer](docs/screenshots/e2e/07-tablet-lawyer.png) |
