# Decisions log

| # | Date | Decision | Reason |
|---|------|----------|--------|
| D1 | 2026-12-03 | Python 3.13 venv (via `py -3.13`) although 3.14 is the default | Django 5.2 LTS and psycopg binary wheels are best supported on 3.13. |
| D2 | 2026-12-03 | Django 5.2 LTS | Current 5.x LTS line, as requested. |
| D3 | 2026-12-03 | **Role is a model** (`accounts.Role`, primary key = `code`, plus name, description), seeded with the six roles by a data migration; `User.role` is a FK to it | PDF §5 lists Role as an entity. Using the code as PK means `user.role_id == "notary"` without a join, so permission checks stay cheap. Roles are global reference data (not tenant-owned). |
| D4 | 2026-12-03 | "Receptionist / case assistant" actor (PDF §2) maps to role code `assistant` | Matches the role list in the instructions. |
| D5 | 2026-12-03 | Added `django-filter` dependency | Needed for the audit-event filters (action, actor, object_type, date range) and later list filtering. |
| D6 | 2026-12-03 | Extra entities beyond PDF §5: Invitation, Availability, JournalSequence, TaskComment, DocumentRequest | Required by page-2 features (invitation, availability, sequential journal reference, task comments, requested uploads). |
| D7 | 2026-12-03 | Routers use optional trailing slash | PDF §6 paths have no trailing slash; Django convention uses one. Both work. |
| D8 | 2026-12-03 | Platform admin users have `tenant = NULL` | They operate across tenants. All other roles require a tenant. |
| D9 | 2026-12-03 | Password-reset uses Django's `default_token_generator` + uid; email backend = console in dev | No real SMTP for the assessment. |
| D10 | 2026-12-03 | Client self-registration: `POST /api/auth/register` with `tenant_slug`; creates User(role=client) + linked `clients.Client` record (linked in Part 2 once clients app exists — Phase 2 adds the FK `Client.portal_user`) | Portal users must be bound to one firm. |
| D11 | 2026-12-03 | Audit CSV export at `GET /api/audit-events/export` (same filters) | "Export a basic operational report" (A8). |
| D12 | 2026-12-03 | Appointment double-booking prevention: PostgreSQL `ExclusionConstraint` (btree_gist) on (notary =, tstzrange(start_at,end_at) &&) where status in confirmed/rescheduled | A1 requires no double-booking; enforce at DB level, not just in code. |
| D13 | 2026-12-03 | Journal immutability enforced twice: model `save()`/`delete()` guards + PostgreSQL trigger blocking UPDATE/DELETE | A3: "cannot be silently edited or deleted", even via raw SQL/queryset `.update()`. |
| D15 | 2026-12-03 | Routers are `SimpleRouter` (no API-root view) | Several apps mount routers under `/api/`; DefaultRouter root views would collide. |
| D16 | 2026-12-03 | `DB connect_timeout=5` in settings | Without it `makemigrations` hung for minutes when PostgreSQL is absent. |
| D17 | 2026-12-03 | Journal reference generated in `NotaryJournalEntry.save()` via `JournalSequence.next_number()` (row lock, per tenant per year) → `NJ-YYYY-000001`; unique (tenant, reference) | Gap-free sequential references; concurrency-safe. |
| D18 | 2026-12-03 | Journal guards: `save()` refuses updates, `delete()` refuses, custom QuerySet blocks `.update()`/`.delete()`; plus DB trigger blocking UPDATE, DELETE and TRUNCATE; check constraint: correction ⇔ supersedes set | Belt and braces for A3. |
| D19 | 2026-12-03 | `AuditEvent` is also append-only at model level (save on existing pk / delete raise); tenant nullable for platform-level events | Audit trail integrity. |
| D20 | 2026-12-03 | Extra fields beyond the spec where workflows need them: e.g. `NotarialAct.identity_check`, `Appointment.confirmed_by/at/reminder_sent_at`, `LegalMatter.team/is_sensitive/notes`, `MatterTask.is_restricted`, `Deadline.kind/assigned_to`, `Invoice.amount_paid/paid_at`, `Payment.refund_of`, `DocumentVersion.original_filename`, `Document.folder/appointment`, `IdentityCheck.is_demo/provider_reference`, `Notification.is_demo` | Needed by PDF features: completion checks, reminders, sensitive files, assistant restrictions, hearings, refunds, document folders. |
| D21 | 2026-12-03 | `SignatureRecord` DB check: demo_esignature can never be legally_compliant; must reference an act or a document | "Distinguish demo e-signatures from legally compliant notarization". |
| D22 | 2026-12-03 | Exclusion constraint covers statuses `confirmed` and `rescheduled` (a rescheduled appointment holds its new slot) and only when notary is set | Requested appointments may overlap until staff confirms. |
| D23 | 2026-12-03 | Uploaded files stored under `tenants/<tenant>/documents/<doc>/v<n>-<uuid>.<ext>` in MEDIA_ROOT; downloads will go through signed API URLs (Part 2), never public media in production | §7 "signed/private file access". |
| D24 | 2026-12-03 | Default currency KES, timezone Africa/Nairobi (configurable per tenant via `jurisdiction_settings` / `Office.timezone`) | Assessment is in EAT; nothing in the PDF fixes a jurisdiction. |
| D14 | 2026-12-03 | Common `TenantOwnedModel` gives every business model `tenant`, `created_at`, `updated_at`; child rows (e.g. InvoiceLine, MatterParty) also carry tenant | Uniform isolation filtering, per PDF §5 "tenant ownership where relevant". |
