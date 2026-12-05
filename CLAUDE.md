# OmniNotary & Legal Services — project memory

**Source of truth: `docs/assignment.pdf`** (OmniTeckno Project 17). When in doubt, re-read it.
**The PDF is confidential and LOCAL-ONLY:** it is git-ignored and was purged from history. Never `git add -f` it, never quote it wholesale into committed files. The repo will be public. Entity names follow PDF §5, API paths follow PDF §6.
Requirement traceability: `docs/REQUIREMENTS.md`. Decisions log: `docs/DECISIONS.md`. Pending manual steps: `docs/SETUP_TODO.md`. Status: `docs/PROGRESS_REPORT.md`.

## Summary
A secure multi-tenant web platform for notary offices, law firms and their clients: appointments, identity checks,
documents/templates, notarial acts + journal, legal matters (conflict checks, tasks, deadlines, approvals), invoicing/payments,
client portal/messaging, reports, audit log. It is an assessment build, **not** an authorization to perform regulated notarizations.

## Stack
- Backend: Python 3.13, Django 5.2 LTS, Django REST Framework, simplejwt (+ token blacklist), django-environ, psycopg 3,
  django-cors-headers, drf-spectacular, django-filter, reportlab (PDF export), pytest + pytest-django, gunicorn.
- Database: PostgreSQL (required: ArrayField, btree_gist ExclusionConstraint, journal triggers).
- Frontend (later): React (Vite) + Tailwind.
- Deploy (later): Nginx reverse proxy + Gunicorn (systemd) on Ubuntu, HTTPS via certbot.

## Folder layout
```
backend/            Django project (manage.py, config/ settings, apps below), .venv/ (never committed)
  config/           settings.py, urls.py, wsgi.py, asgi.py
  core/             TimeStampedModel, TenantOwnedModel, TenantScopedViewSetMixin, permissions, exception handler, adapters/
  accounts/         Role, Tenant, Office, User, Invitation + auth endpoints
  audit/            AuditEvent + log_event() + /api/audit-events/
  clients/          Client, ClientConsent, IdentityCheck
  scheduling/       Service, Availability, Appointment
  notary/           NotarialAct, NotaryJournalEntry, JournalSequence, SignatureRecord
  matters/          LegalMatter, MatterParty, ConflictCheck, MatterTask, TaskComment, Deadline, Approval
  documents/        Document, DocumentVersion, Template, DocumentRequest
  billing/          Invoice, InvoiceLine, Payment
  comms/            Message, Notification (+ send_reminders command)
  reports/          /api/reports/overview + export (no models)
  portal/           /api/portal/* client portal (no models)
  public/           /api/public/{slug}/services + appointment-requests (no auth, no models)
  tests/            pytest suite (scenarios A1–A8, security, auth)
  scripts/          setup_db.ps1
frontend/           React app (Vite + TS + Tailwind) — see "Frontend" below
deploy/             nginx, gunicorn/systemd, backup scripts (later)
docs/               assignment.pdf, REQUIREMENTS.md, DECISIONS.md, SETUP_TODO.md, PROGRESS_REPORT.md
```

## Architecture rules (mandatory for all parts)
1. **Shared-schema multi-tenancy.** Every business model has a `tenant` FK (inherit `core.models.TenantOwnedModel`).
   Every API viewset uses `core.mixins.TenantScopedViewSetMixin`, which filters every queryset by `request.user.tenant`
   and assigns `tenant` on create. Never trust a tenant id from the request body.
   Clients (role `client`) see only their own records (override `filter_for_client(qs)` per viewset).
   `platform_admin` can see across tenants.
2. **Roles:** `platform_admin, firm_admin, notary, lawyer, assistant, client` (Role model, PK = code; `user.role_id` is the code).
   Permission classes in `core.permissions`: `IsPlatformAdmin, IsFirmAdmin, IsNotary, IsLawyer, IsStaff, IsClient, HasAnyRole(...)`.
   `IsStaff` = firm_admin, notary, lawyer, assistant (platform_admin also passes).
3. **Auth:** simplejwt with token blacklist; custom `accounts.User` with email login (`USERNAME_FIELD = "email"`).
4. **Settings:** django-environ; `backend/.env.example` committed, `backend/.env` never committed.
5. drf-spectacular Swagger at `/api/docs/` (schema `/api/schema/`); CORS origins from env; DRF throttling: `anon`, `user`, stricter `login` scope.
6. **Errors:** custom exception handler → `{"error": {"code", "message", "details"}}` for every error response.
7. **core app:** `TimeStampedModel` (created_at, updated_at), `TenantOwnedModel` (tenant FK + timestamps).
8. **audit app:** `AuditEvent` + `audit.services.log_event(request, action, obj=None, metadata=None)` — call it on **every state change**
   (create/update/delete/workflow transition/login/logout). Action names: dotted lowercase, e.g. `appointment.confirmed`.
9. **Mock adapters** live in `core/adapters/` (identity, sms, payment, esignature). Every record they create has `is_demo=True`
   (or `is_test_mode=True` for payments). Never claim legal validity; `SignatureRecord.legally_compliant` defaults False.
   Jurisdiction rules live in `Tenant.jurisdiction_settings` (JSON).
10. **Seed data is synthetic** (IDs like `DEMO-ID-0001`, `@example.com` emails). Never real national IDs or real legal documents.
11. **Immutability:** NotaryJournalEntry is append-only (model guards + PostgreSQL trigger). Corrections create a new entry with
    `entry_type="correction"` and `supersedes` FK. Documents change via new DocumentVersion, never overwrite.
12. Business rule: no completed NotarialAct without verified IdentityCheck, authorized notary and required evidence.

## Conventions
- Run commands from `backend/` with `.\.venv\Scripts\python.exe manage.py ...` (Windows PowerShell).
- Database: owner's PostgreSQL 18 on **port 7000** (`scripts/setup_db.ps1`). `ENV_FILE=<path>` overrides which .env is read
  (used to point at a private dev cluster). Tests: `.\.venv\Scripts\python.exe -m pytest` — **never `transaction=True`**
  (journal TRUNCATE trigger breaks flush; DECISIONS D31).
- Workflow logic lives in `<app>/services.py`; views stay thin. Business-rule refusals raise
  `core.exceptions.WorkflowError(code, message, details)` → 409 `{"error": {...}}`.
- ViewSets: `TenantScopedViewSetMixin` + `action_permissions` dict; serializers extend `core.serializers.TenantModelSerializer`
  (tenant read-only, FK querysets tenant-filtered). Routers: `core.routers.OptionalSlashRouter`.
- Use `select_for_update(of=("self",))` when combined with `select_related` (PostgreSQL outer-join rule).
- API paths: `/api/<plural-kebab>/` exactly as PDF §6 (`/api/auth/login`, `/api/clients`, `/api/appointments`, `/api/identity-checks/{id}/review`,
  `/api/notarial-acts`, `/api/notarial-acts/{id}/complete`, `/api/matters`, `/api/matters/{id}/tasks`, `/api/documents/upload`,
  `/api/documents/{id}/versions`, `/api/invoices`, `/api/reports/overview`). Routers use `trailing_slash="/?"` so both forms work.
- Reference numbers: `NJ-YYYY-000001` (journal), `MAT-YYYY-0001` (matters), `INV-YYYY-0001` (invoices) — unique per tenant, generated in a transaction.
- Money: `DecimalField(max_digits=12, decimal_places=2)`; rates as percent `DecimalField(5,2)`.
- Status fields use `models.TextChoices`. State transitions happen in service functions / viewset actions, never by free PATCH of status.
- Tests: pytest + pytest-django (`backend/pytest.ini`). Git: commit per phase, conventional commit messages.
- Record any ambiguity resolution in `docs/DECISIONS.md`; anything requiring the DB or the owner's action in `docs/SETUP_TODO.md`.

## Demo data, docs & deployment (Part 3)
- `manage.py seed_demo` / `reset_demo --yes [--reseed]` (core/demo_seed.py, core/demo_reset.py). Password `Demo@12345`.
  Reset needs `ALLOW_DEMO_RESET=True`; it uses the transaction-local journal-trigger bypass (DECISIONS D54) — never add
  other bypasses. Accounts & video stories: `docs/DEMO_ACCOUNTS.md`.
- Revenue in reports only for platform_admin, firm_admin, lawyer (D53).
- API docs: regenerate `docs/openapi.yaml` (`manage.py spectacular --file ../docs/openapi.yaml --validate`) and
  `docs/postman_collection.json` (`python scripts/make_postman.py`) after API changes.
- Deployment: `deploy/` + `docs/DEPLOYMENT.md` (Ubuntu 24.04, `setup_server.sh` idempotent).
  Free permanent target (D79): `render.yaml` (API, `DATABASE_URL` = Supabase session pooler, `FILE_STORAGE=database`,
  `seed_demo --if-empty` on start) + `frontend/wrangler.toml` / `frontend/worker/index.ts` (assets + /api proxy). Shell scripts must stay LF
  (`.gitattributes`). CI: `.github/workflows/tests.yml`.

## Frontend (final day)
- `frontend/`: React 18 + TS (strict) + Vite 6 + Tailwind v4. Brand tokens ONLY in `src/theme.css` (sources: docs/BRANDING.md).
- `src/lib/api.ts` (axios, memory access token, refresh in localStorage, single silent refresh, `ApiError` with `.missing`),
  `src/lib/hooks.ts` (`useList`/`useOne`/`useAction` — 409s with `details.missing` feed `BlockedActionAlert`).
- Shared components: `components/ui.tsx`, `DataTable`, `StatusPill` (one colour map), `overlays` (Modal/Drawer/ConfirmDialog/Tabs),
  `misc` (DemoBadge, DemoBanner, BlockedActionAlert, FileUpload, Timeline), `domain` (appointment actions, document buttons, upload dialog).
- Run: `cd frontend; npm run dev` (proxy /api → :8000). Gates: `npm run typecheck` and `npm run build` must stay clean.
- Never add CDN assets (Nginx CSP); fonts via @fontsource; Swagger via drf-spectacular-sidecar.
