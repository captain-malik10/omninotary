# Progress report — Part 2 of 3 (business logic, APIs, tests)

Date: 2026-12-03 · Status: **Steps A–D complete. 38/38 tests pass on PostgreSQL 18.** Stopped as instructed (no seed data, no frontend).

## ⚠ Action needed first
The postgres password in the instructions was the literal placeholder `PUT_YOUR_POSTGRES_PASSWORD_HERE`, so login as
`postgres` failed. I did **not** touch your server's auth config. Run this once and type the real password when asked:
```powershell
cd C:\Users\MALIK\Desktop\omninotary\backend
powershell -ExecutionPolicy Bypass -File scripts\setup_db.ps1
```
It creates the `omninotary` role with a random 40-character password, the database and `btree_gist` (in the database and in `template1`).
It then writes `DB_PASSWORD` to `backend/.env`, runs `migrate`, and checks the constraint and triggers.
Your PostgreSQL listens on **port 7000**, not 5432; I read this from its installation summary.
I developed and tested against a **private throwaway PostgreSQL 18 cluster** (`initdb` from your installed binaries, in the
Claude scratchpad, 127.0.0.1:7001), which I have now stopped. All test results below come from that real PostgreSQL instance.

## Commits (Part 2)
| Hash | Message |
|------|---------|
| a9ea403 | fix: local-only PDF, Mogadishu/USD defaults, task priority ordering |
| c93573c | chore(db): PostgreSQL setup script, port 7000, ENV_FILE override |
| 62db112 | feat(api): business workflows and REST APIs for all modules |
| 7f174c4 | test: PDF acceptance scenarios A1-A8, security and auth tests |
| (this)  | docs: part 2 report, requirements status, decisions |

## Step A — fixes
- **Confidentiality:** `docs/assignment.pdf` was purged from every commit (filter-branch, refs/original removed, reflog expired, gc).
  `git log --all -- docs/assignment.pdf` is now empty and the old blob no longer exists. The file is still on disk (35,124 bytes)
  and listed in `.gitignore`, and CLAUDE.md says it is local-only. All commit hashes from Part 1 have changed.
- Defaults: `TIME_ZONE=Africa/Mogadishu` (settings, .env.example, .env, Office default) and currency `USD`
  (Invoice default, jurisdiction example). Migrations: `accounts 0003`, `billing 0003`.
- MatterTask ordering: a derived `priority_rank` (urgent 4 > high 3 > medium 2 > low 1), then due date (nulls last). Migration `matters 0002`.
- Also added `core.ReferenceSequence` (row-locked MAT/INV/RCT numbering, migration `core 0002`).

## Step B — database
- `backend/scripts/setup_db.ps1` does all of Step B; I verified it end-to-end on the private cluster.
- `migrate` applied all migrations. Verified in PostgreSQL:
  - `appointment_no_notary_overlap` = `EXCLUDE USING gist (notary_id WITH =, tstzrange(start_at, end_at) WITH &&) WHERE notary_id IS NOT NULL AND status IN ('confirmed','rescheduled')`
  - triggers on `notary_notaryjournalentry`: `notary_journal_immutable` (UPDATE/DELETE), `notary_journal_no_truncate`
  - the 6 roles are seeded
- Tests only use rollback transactions, never `transaction=True` (DECISIONS D31).

## Step C — business logic & APIs
Workflow code lives in `services.py` per app. ViewSets use `TenantScopedViewSetMixin`, per-action role permissions and
`TenantModelSerializer`, which also rejects foreign keys pointing into another tenant. Every state change calls `log_event`.
Business-rule refusals return 409 `{"error": {"code", "message", "details"}}`.

### Endpoints (routes work with or without a trailing slash)
**PDF §6 (all present):** `POST /api/auth/login` · `GET/POST /api/clients` · `GET/POST /api/appointments` ·
`PATCH /api/appointments/{id}` · `POST /api/identity-checks/{id}/review` · `GET/POST /api/notarial-acts` ·
`POST /api/notarial-acts/{id}/complete` · `GET/POST /api/matters` · `GET/POST /api/matters/{id}/tasks` ·
`POST /api/documents/upload` · `GET /api/documents/{id}/versions` · `GET/POST /api/invoices` · `GET /api/reports/overview`

| Area | Endpoints |
|------|-----------|
| Auth | `/api/auth/` login, refresh, logout, me, register, invite, invitations, accept-invite, password-reset, password-reset/confirm |
| Admin | `/api/tenants` (platform admin; firm admin edits own jurisdiction settings), `/api/offices`, `/api/users`, `/api/roles` |
| Audit | `/api/audit-events` (filters: action, actor, object_type, object_id, date_from/to), `/api/audit-events/export` (CSV) |
| Clients | `/api/clients`, `/api/consents`, `/api/identity-checks` (+ `/{id}/review` with decision verify, reject or simulate) |
| Scheduling | `/api/services`, `/api/availabilities`, `/api/appointments` (+ PATCH transitions, `/slots`) |
| Notary | `/api/notarial-acts` (+ `/{id}/start`, `/complete`, `/cancel`, `/corrections`), `/api/journal-entries` (read-only, filtered), `/api/signature-records` |
| Matters | `/api/matters` (+ `/{id}/conflict-check`, `/assign-lawyer`, `/open`, `/submit-review`, `/close`, `/archive`, `/tasks`), `/api/matter-parties`, `/api/conflict-checks` (+ `/{id}/resolve`), `/api/tasks` (+ `/transition`, `/review`, `/comments`; `?overdue=1`), `/api/task-comments`, `/api/deadlines`, `/api/approvals` (+ `/approve`, `/reject`) |
| Documents | `/api/documents` (search, `?tag=`, category, folder; `/upload`, `/{id}/versions`, `/{id}/download-url`), `/api/files/{signed-token}`, `/api/templates` (+ `/render`, `/submit-review`, `/export-pdf`), `/api/document-requests` (+ `/fulfil`) |
| Billing | `/api/invoices` (+ PATCH draft lines, `/issue`, `/pay`, `/refund`, `/void`), `/api/payments` |
| Comms | `/api/messages` (+ `/read`), `/api/notifications` (+ `/read`, `/read-all`, `/unread-count`) |
| Reports | `/api/reports/overview`, `/api/reports/export` (CSV) |
| Portal | `/api/portal/` me, consents, timeline, appointments (+ create, cancel), matters, invoices (+ pay), documents (+ upload, versions, download-url), document-requests (+ fulfil), messages (+ send, read), identity-checks, notifications |
| Public | `/api/public/{slug}`, `/api/public/{slug}/services`, `POST /api/public/{slug}/appointment-requests` |
| Command | `manage.py send_reminders` (appointments within 24h, deadlines within remind_days_before; demo SMS plus in-app notification; idempotent) |

OpenAPI: `spectacular --validate` → **0 errors**, 136 paths. The 35 warnings are cosmetic: enum-name collisions and untyped `SerializerMethodField`s.

### Key rules implemented
- **Appointments:** the transition map returns 409 `invalid_transition` for disallowed moves. Confirm needs a notary and a fee, a slot inside that notary's Availability,
  and no overlap. Overlap is checked by the app and again by the database constraint; the database `IntegrityError` becomes 409 `double_booking`.
  Every action except confirm needs a `status_reason`. The client is notified on every change.
- **Identity:** only the masked ID number is stored. Review sets reviewer, time and expiry (from jurisdiction settings, default 365 days), and a rejection needs a reason.
  `simulate` uses the demo adapter. Expired checks are marked expired, and the client's status always mirrors the latest check.
- **Notarial acts:** completion returns 409 `act_completion_blocked` listing **every** missing item (identity, authorised notary,
  assigned notary, required document categories). On success, one transaction completes the act, creates the journal entry
  `NJ-YYYY-000001`, creates a demo SignatureRecord (`is_demo=True`, `legally_compliant=False`), marks the appointment completed and writes the audit events.
  Corrections become new journal entries linked to the entry they supersede.
- **Matters:** `MAT-YYYY-0001` numbering and conflict search. A matter cannot open until its latest check is clear or resolved and a lawyer is assigned.
  It closes only when all tasks are done and all approvals are approved, and it can be archived only after closing.
- **Tasks:** assistants cannot edit restricted tasks. A task that needs review reaches done only when its reviewer approves.
- **Documents:** extension plus content check plus 10 MB limit. Each version is immutable and stores a sha256. Signed links last 5 minutes. Sensitive-file and client-visibility rules are enforced.
  Templates go draft → review → approval → PDF export (ReportLab, watermarked "DEMO — not a legally valid notarization").
- **Billing:** totals, discount and tax are computed on the server. Payments run in test mode through the demo adapter and produce a receipt PDF (`RCT-…`).
  Refunds are recorded as Payment kind=refund, and the invoice status updates automatically.

## Step D — tests (pytest-django, real PostgreSQL)
```
.\.venv\Scripts\python.exe -m pytest    →    38 passed in 9.15s
```
| File | Tests |
|------|-------|
| `tests/test_scenarios.py` (10) | test_scenario_1 … test_scenario_8 (A1–A8), plus 2b (expired ID blocks completion) and 6b (invoice from appointment) |
| `tests/test_auth.py` (7) | login + profile, failed login + structured error format, login throttling (429), logout blacklist, client registration, invite/accept, password reset |
| `tests/test_security.py` (21) | tenant isolation on clients/documents/matters/invoices (×4), platform admin scope, cross-tenant foreign keys, role permissions, restricted tasks, priority ordering, invalid transition 409, return-for-evidence/availability, upload type, content and size limits, sensitive document access and search, journal immutability at the database level (trigger), exclusion constraint, signed-URL expiry (410) and tampering (403), media not publicly routed, template → PDF, reminders, public endpoints, identity simulation |

## Decisions
D25–D52 were added to `docs/DECISIONS.md`. The most important:
- **D30:** the private cluster (because of the placeholder password).
- **D32:** custom router, because DRF 3.18 broke `trailing_slash="/?"`.
- **D33:** `WorkflowError` for 409s.
- **D34:** serializers filter foreign keys by tenant.
- **D36–D39:** appointment, identity and completion rules.
- **D45:** invoice math.
- **D47–D48:** signed URLs and sensitive-document access.
- **D49:** report window is −30 to +30 days.

## Incomplete / known limitations
- Your real database (port 7000) is **not** set up yet. Run `setup_db.ps1` (see top).
- No seed data, frontend, Nginx/Gunicorn configuration or README yet (Part 3, as instructed).
- Reports are visible to all staff roles, including revenue (D49). Tighten this if assistants should not see revenue.
- The demo adapters always succeed (payments) or follow the `DEMO-ID-` rule (identity). No real providers are integrated, by design (PDF §8).
- 35 cosmetic OpenAPI warnings remain.

## What you need to do when you return
1. Run `scripts\setup_db.ps1` with the real postgres password.
2. Run `.\.venv\Scripts\python.exe -m pytest` (expect 38 passed), then `createsuperuser` and `runserver`, and open http://127.0.0.1:8000/api/docs/.
3. Start Part 3: seed data (`DEMO-ID-0001`, test accounts), the React frontend and deployment.
