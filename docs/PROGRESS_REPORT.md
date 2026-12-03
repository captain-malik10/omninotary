# Progress report — Part 1 of 3 (memory + foundation + data model)

Date: 2026-12-03 · Repo: local git, 3 commits · Status: **Phases 0–2 complete; stopped as instructed.**

## Commits
| Hash | Message |
|------|---------|
| 8f29e03 | docs: project memory and requirements traceability |
| 5f26d17 | feat(accounts): tenants, users, JWT auth and audit log |
| 248ecdd | feat(models): complete data model for all PDF entities |

## Phase 0 — Project memory
- `docs/assignment.pdf` (moved from the root PDF), read in full.
- `CLAUDE.md`: summary, stack, folder layout, the 12 architecture rules, conventions, "PDF is the source of truth".
- `docs/REQUIREMENTS.md`: ~90-row traceability table covering §2, §3, all 16 page-2 features, §4 screens, §5 entities, §6 paths, §7, §8, §9 A1–A8, §10.
- `docs/DECISIONS.md` (D1–D24), root `.gitignore`.

## Phase 1 — Foundation (`backend/`, Django project `config`)
- **Settings** (django-environ): PostgreSQL, JWT (simplejwt + blacklist, rotation), CORS/CSRF from env, drf-spectacular,
  throttling `anon` / `user` / `login`, upload limits, console email, HTTPS hardening when `DEBUG=False`.
- **core**: `TimeStampedModel`, `TenantOwnedModel`, `TenantScopedViewSetMixin` (tenant filter + assign on create,
  client scoping via `client_lookup`, platform-admin cross-tenant), permissions (`IsPlatformAdmin, IsFirmAdmin, IsNotary,
  IsLawyer, IsStaff, IsClient, HasAnyRole(...)`, `IsSameTenant`), structured exception handler + `BusinessRuleViolation` (409),
  `LoginRateThrottle`, mock adapters `core/adapters/{identity,sms,payment,esignature}.py` (all is_demo / test mode).
- **accounts**: `Role` (PK = code, seeded by data migration 0002 with the 6 roles), `Tenant`, `Office`, `User` (email login,
  custom manager), `Invitation`.
- **Endpoints (all audited):**
  `POST /api/auth/login` (tokens + profile) · `POST /api/auth/refresh` · `POST /api/auth/logout` (blacklist) ·
  `GET/PATCH /api/auth/me` · `POST /api/auth/register` (client self-registration by `tenant_slug`) ·
  `POST /api/auth/invite` + `GET /api/auth/invitations` (firm_admin) · `POST /api/auth/accept-invite` ·
  `POST /api/auth/password-reset` · `POST /api/auth/password-reset/confirm`.
- **audit**: `AuditEvent` (append-only), `log_event(request, action, obj, metadata)`,
  `GET /api/audit-events/` (filters: action, actor, object_type, object_id, date_from, date_to; search; ordering;
  firm_admin = own tenant, platform_admin = all or `?tenant=`), `GET /api/audit-events/export` (CSV).
- Swagger: `/api/docs/`, schema `/api/schema/`.

## Phase 2 — Data model (all PDF §5 entities + supporting ones)
| App | Models |
|-----|--------|
| accounts | Role, Tenant, Office, User, Invitation |
| audit | AuditEvent |
| clients | Client, ClientConsent, IdentityCheck |
| scheduling | Service, Availability, Appointment |
| notary | NotarialAct, NotaryJournalEntry, JournalSequence, SignatureRecord |
| matters | LegalMatter, MatterParty, ConflictCheck, MatterTask, TaskComment, Deadline, Approval |
| documents | Document (tags ArrayField + GIN index), DocumentVersion, Template, DocumentRequest |
| billing | Invoice, InvoiceLine, Payment |
| comms | Message, Notification |

All 27 §5 entities exist. Every business model has `tenant`, `created_at`, `updated_at`; all are registered in Django admin.

**Database-level guarantees**
- `core/0001_btree_gist` → `BtreeGistExtension`; `scheduling.Appointment` has `ExclusionConstraint appointment_no_notary_overlap`
  (same notary, overlapping `tstzrange(start_at, end_at)`, status confirmed/rescheduled) → A1.
- `notary/0003_journal_immutable_trigger` → PL/pgSQL trigger blocking UPDATE/DELETE (and TRUNCATE) on the journal table → A3.
- Model guards: `NotaryJournalEntry.save()` refuses updates, `delete()` refuses, its QuerySet blocks `.update()` / `.delete()`;
  references `NJ-YYYY-000001` from a row-locked `JournalSequence`; unique (tenant, reference); check constraint correction ⇔ supersedes.
- Other constraints: unique matter/invoice numbers per tenant, unique document version numbers, end > start checks,
  demo e-signature can never be `legally_compliant`, approvals need a subject.

## Commands run and results
| Command | Result |
|---------|--------|
| `python --version` | Not on PATH (Store alias). `py` launcher found Python 3.14.2 and 3.13 → used **3.13** (D1) |
| `git --version` | git 2.51.0.windows.1 |
| `py -3.13 -m venv backend/.venv` + `pip install …` | OK — Django 5.2.20, DRF 3.18.3, simplejwt 5.5.1, psycopg 3.3.9, drf-spectacular 0.30.0 … (pinned in `backend/requirements.txt`) |
| `manage.py check` | **System check identified no issues (0 silenced).** |
| `manage.py makemigrations` | **OK.** Created migrations for accounts, audit, clients, billing, comms, documents, matters, notary, scheduling (plus hand-written core/0001, accounts/0002, notary/0003). Expected warning: could not check migration history because there is no DB. |
| `manage.py makemigrations --check --dry-run` | **No changes detected** |
| `manage.py spectacular --validate` | Schema valid, 0 errors (fixed 3 warnings with `swagger_fake_view` guards) |
| `manage.py migrate` | **Not run.** PostgreSQL is not installed or listening on :5432 |

## Incomplete / known issues
- Migrations have not been applied to a real database, so the trigger, the exclusion constraint and the auth endpoints have not been run end-to-end yet.
- No tests yet (the instructions put them in Part 2). The auth/audit endpoints are verified only by `check`, URL resolution and schema generation.
- The Phase 1 commit also picked up the empty Phase 2 app scaffolding and the early clients/scheduling model files. The history is still meaningful, just not perfectly split.
- `_link_client_profile` (registration/accept-invite for clients) creates or links the `clients.Client` record. It becomes active now that the clients app is installed.
- `docs/assignment.pdf` is marked confidential and is committed. Remove it before any public push (see SETUP_TODO).
- The venv Python prints a harmless warning: "Could not find platform independent libraries <prefix>".

## What you need to do when you return
1. Follow **`docs/SETUP_TODO.md`**: install PostgreSQL, create the role/DB and `btree_gist`, set `DB_PASSWORD` in `backend/.env`, then run
   `.\.venv\Scripts\python.exe manage.py migrate` and `createsuperuser`.
2. Optionally check http://127.0.0.1:8000/api/docs/ and try `/api/auth/login`.
3. Start **Part 2**: business-logic APIs on the §6 paths, seed data (`DEMO-ID-0001` style), and pytest suites for A1–A8.
