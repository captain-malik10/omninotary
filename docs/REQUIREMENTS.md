# Requirements traceability (source: docs/assignment.pdf)

Status legend: `todo` · `models` · `api` (endpoint done) · `api+tested` (endpoint + automated test on PostgreSQL) · `ui` · `done`.
Updated 2026-12-05 (quality pass): 53 backend tests (89% coverage) + 10 Playwright E2E incl. axe accessibility; refresh-token rotation on; N+1 removed with query budgets; OpenAPI 0 warnings; ruff + ESLint clean. Remaining: live VPS deployment and demo recording (owner). Senior review: docs/REVIEW_NEXT_STEPS.md.
Parts: P1 = foundation + models, P2 = business APIs + seed + tests, P3 = frontend + deployment.

## §2 Actors and permissions
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| R-2.1 | §2 | Platform admin: tenants, plans, audit oversight, global settings | accounts.Tenant (plan, jurisdiction_settings), IsPlatformAdmin, /api/audit-events (all tenants) | Platform settings screen | test_permissions | api+tested + UI |
| R-2.2 | §2 | Firm admin: offices, employees, services, pricing, templates, permissions | Office, User, Invitation, Service, Template; IsFirmAdmin | Admin dashboard/settings | test_permissions | api+tested + UI |
| R-2.3 | §2 | Notary: accept appointments, review ID evidence, conduct acts, journal, issue records | Appointment, IdentityCheck, NotarialAct, NotaryJournalEntry; IsNotary | Notary workbench | test_notary_flow | api+tested + UI |
| R-2.4 | §2 | Lawyer: matters, clients, tasks, documents, hearings, billing | LegalMatter, MatterTask, Deadline, Document, Invoice; IsLawyer | Lawyer workbench | test_matters | api+tested + UI |
| R-2.5 | §2 | Assistant: schedule, intake, collect documents, update non-restricted tasks | role `assistant`, IsStaff; restricted-task check | Calendar / intake | test_permissions | api+tested + UI |
| R-2.6 | §2 | Client: request service, upload, follow status, pay, download permitted files | role `client`, client-scoped querysets | Client portal | test_client_isolation | api+tested + UI |

## §3 Core business logic
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| R-3.1 | §3 Notary flow | Client selects service + location/mode, requests appointment with files | Appointment(mode, office), DocumentRequest/Document | Public directory + request form | test_appointments | api+tested + UI |
| R-3.2 | §3 | Staff confirms availability and fee | Appointment.fee, status confirmed, Availability, exclusion constraint | Calendar | test_appointments | api+tested + UI |
| R-3.3 | §3 | Notary checks identity + required docs | IdentityCheck, Service.required_documents | Notary workbench | test_notary_flow | api+tested + UI |
| R-3.4 | §3 | Record act type, date, participants, evidence, outcome | NotarialAct(act_type, parties, evidence, outcome, completed_at) | Act form | test_notary_flow | api+tested + UI |
| R-3.5 | §3 | Final document stored with verifiable record + immutable audit trail | DocumentVersion.sha256, NotaryJournalEntry (append-only), AuditEvent | Journal view | test_journal_immutable | api+tested + UI |
| R-3.6 | §3 | Request may be rejected, rescheduled, returned for missing evidence | Appointment.status (+status_reason) | Notary workbench | test_appointments | api+tested + UI |
| R-3.7 | §3 Legal flow | Intake → conflict check → matter → lawyer → tasks/milestones/docs → approval → invoice → closure/archive | LegalMatter.status, ConflictCheck, MatterTask, Deadline, Approval, Invoice | Lawyer workbench | test_matter_flow | api+tested + UI |
| R-3.8 | §3 | Only authorized staff access sensitive matter files | Document.is_sensitive, visibility; object permissions | — | test_document_access | api+tested + UI |
| R-3.9 | §3 Rules | No completed act without verified ID, authorized notary, required evidence | NotarialAct complete action validation | — | test_notary_flow | api+tested + UI |
| R-3.10 | §3 Rules | Corrections create a new version, never overwrite | NotaryJournalEntry(entry_type correction, supersedes), DocumentVersion | — | test_journal_immutable | api+tested + UI |
| R-3.11 | §3 Rules | Jurisdiction-dependent rules configurable; no legal-validity claim | Tenant.jurisdiction_settings, SignatureRecord.legally_compliant=False, is_demo | Disclaimer banners | — | api+tested + UI |

## Page 2 — Mandatory features
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| F-01 | p2 Auth & tenancy | Registration/invitation, login/logout, password reset, firm separation, roles, permission checks | accounts: /api/auth/*, Invitation, TenantScopedViewSetMixin, core.permissions | Login, register, accept invite, reset | test_auth | api+tested + UI |
| F-02 | p2 Client intake | Individual/business profiles, contacts, ID status, consent, linked matters | clients.Client, ClientConsent; LegalMatter.client | Intake screen | test_clients | api+tested + UI |
| F-03 | p2 Appointments | Availability, service selection, booking, confirmation, rescheduling, cancellation, reminders | scheduling.*, comms.Notification | Calendar | test_appointments | api+tested + UI |
| F-04 | p2 Service catalog | Affidavits, acknowledgments, certified copies, witnessing, configurable types | Service.category (+ other), tenant-configurable | Public directory | test_services | api+tested + UI |
| F-05 | p2 Identity verification | Upload ID evidence, review state, reviewer/time, expiry, rejection reason, simulated | IdentityCheck, core.adapters.identity | ID check review | test_identity | api+tested + UI |
| F-06 | p2 Document management | Upload, tag, search, preview, versions, access restrictions, secure download | Document(tags, visibility, is_sensitive), DocumentVersion(sha256) | Document folders | test_documents | api+tested + UI |
| F-07 | p2 Notarial journal | Sequential reference, act type, parties, timestamp, status, location, notary, evidence, audit history | NotaryJournalEntry, JournalSequence, NotarialAct | Act journal | test_journal | api+tested + UI |
| F-08 | p2 Templates | Template fields, draft generation, review, approval, final PDF export | Template(fields, body, status), Approval, reportlab | Template editor | test_templates | api+tested + UI |
| F-09 | p2 Signature/seal | Signature + seal metadata; demo vs legally compliant | SignatureRecord(is_demo, legally_compliant, seal_identifier) | Act detail | test_signatures | api+tested + UI |
| F-10 | p2 Legal matters | Matter number, category, client, lawyer, status, notes, tasks, dates, closure | LegalMatter | Matters list/detail | test_matters | api+tested + UI |
| F-11 | p2 Conflicts & deadlines | Conflict search, resolution, deadlines, reminders | ConflictCheck, Deadline(remind_days_before) | Matter detail | test_conflicts | api+tested + UI |
| F-12 | p2 Tasks & workflow | Assignment, priority, due date, comments, review steps, completion checks | MatterTask(requires_review, reviewer), TaskComment | Task board | test_tasks | api+tested + UI |
| F-13 | p2 Fees & invoicing | Pricing, invoices, discounts/tax, receipts, payment status, refunds | Service(base_price, tax_rate), Invoice, InvoiceLine, Payment(kind refund) | Invoices | test_invoices | api+tested + UI |
| F-14 | p2 Client portal & comms | Status timeline, secure messages, requested uploads, notifications, downloads | Message, Notification, DocumentRequest, AuditEvent timeline | Client portal | test_portal | api+tested + UI (live updates, email notifications) |
| F-15 | p2 Reports & dashboards | Appointments, pending verification, matters, revenue, overdue tasks, notarial volume, exports | /api/reports/overview (+ CSV) | Dashboards/reports | test_reports | api+tested (revenue restricted D53) + UI |
| F-16 | p2 Security & audit | Object-level permissions, HTTPS, validation, rate limits, activity logs, backups | permissions, throttling, AuditEvent, /api/audit-events, deploy/backup | Audit screen | test_audit | api+tested + UI |

## §4 Required prototype screens
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| S-1 | §4 | Public service directory + appointment request form | /api/services (public), /api/appointments | PublicServices, RequestForm | e2e/manual | done (UI: / , /f/:slug, success page) |
| S-2 | §4 | Firm admin dashboard: workload, revenue, alerts | /api/reports/overview | AdminDashboard | manual | done (UI: /dashboard) |
| S-3 | §4 | Notary workbench: pending requests, ID checks, act journal, document review | appointments, identity-checks, notarial-acts, journal | NotaryWorkbench | manual | done (UI: /notary — Story A verified) |
| S-4 | §4 | Lawyer workbench: matters, deadlines, tasks, document folders | matters, deadlines, tasks, documents | LawyerWorkbench | manual | done (UI: /lawyer, /matters/:id, /lawyer/reviews — Story B verified) |
| S-5 | §4 | Client portal: bookings, matters, invoices, messages, downloads | client-scoped endpoints | ClientPortal | manual | done (UI: /portal/*) |
| S-6 | §4 | Calendar, intake, document editor/template screen, reporting, user settings | various | Calendar, Intake, TemplateEditor, Reports, Settings | manual | done (UI: /calendar, /clients, /templates, /reports, /settings, /invoices) |

## §5 Entities
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| E-01 | §5 | Tenant | accounts.Tenant | — | — | done (migrations applied) |
| E-02 | §5 | Office | accounts.Office | — | — | done (migrations applied) |
| E-03 | §5 | User | accounts.User | — | — | done (migrations applied) |
| E-04 | §5 | Role | accounts.Role (D3) | — | — | done (migrations applied) |
| E-05 | §5 | Client | clients.Client | — | — | done (migrations applied) |
| E-06 | §5 | ClientConsent | clients.ClientConsent | — | — | done (migrations applied) |
| E-07 | §5 | IdentityCheck | clients.IdentityCheck | — | — | done (migrations applied) |
| E-08 | §5 | Service | scheduling.Service | — | — | done (migrations applied) |
| E-09 | §5 | Appointment | scheduling.Appointment | — | — | done (migrations applied) |
| E-10 | §5 | NotarialAct | notary.NotarialAct | — | — | done (migrations applied) |
| E-11 | §5 | NotaryJournalEntry | notary.NotaryJournalEntry | — | — | done (migrations applied) |
| E-12 | §5 | LegalMatter | matters.LegalMatter | — | — | done (migrations applied) |
| E-13 | §5 | MatterParty | matters.MatterParty | — | — | done (migrations applied) |
| E-14 | §5 | ConflictCheck | matters.ConflictCheck | — | — | done (migrations applied) |
| E-15 | §5 | MatterTask | matters.MatterTask | — | — | done (migrations applied) |
| E-16 | §5 | Deadline | matters.Deadline | — | — | done (migrations applied) |
| E-17 | §5 | Document | documents.Document | — | — | done (migrations applied) |
| E-18 | §5 | DocumentVersion | documents.DocumentVersion | — | — | done (migrations applied) |
| E-19 | §5 | Template | documents.Template | — | — | done (migrations applied) |
| E-20 | §5 | Approval | matters.Approval | — | — | done (migrations applied) |
| E-21 | §5 | SignatureRecord | notary.SignatureRecord | — | — | done (migrations applied) |
| E-22 | §5 | Invoice | billing.Invoice | — | — | done (migrations applied) |
| E-23 | §5 | InvoiceLine | billing.InvoiceLine | — | — | done (migrations applied) |
| E-24 | §5 | Payment | billing.Payment | — | — | done (migrations applied) |
| E-25 | §5 | Message | comms.Message | — | — | done (migrations applied) |
| E-26 | §5 | Notification | comms.Notification | — | — | done (migrations applied) |
| E-27 | §5 | AuditEvent | audit.AuditEvent | — | — | done (migrations applied) |
| E-28 | §5 | created_at, updated_at, tenant ownership | core.TimeStampedModel / TenantOwnedModel | — | — | done (migrations applied) |

## §6 API contract
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| A-01 | §6 | POST /api/auth/login | accounts.views.LoginView | Login | test_auth | api+tested |
| A-02 | §6 | GET/POST /api/clients | clients viewset | Intake | test_clients | api+tested |
| A-03 | §6 | GET/POST /api/appointments | scheduling viewset | Calendar/Request form | test_appointments | api+tested |
| A-04 | §6 | PATCH /api/appointments/{id} | scheduling viewset | Calendar | test_appointments | api+tested |
| A-05 | §6 | POST /api/identity-checks/{id}/review | clients IdentityCheck viewset action | Notary workbench | test_identity | api+tested |
| A-06 | §6 | GET/POST /api/notarial-acts | notary viewset | Notary workbench | test_notary_flow | api+tested |
| A-07 | §6 | POST /api/notarial-acts/{id}/complete | notary viewset action | Notary workbench | test_notary_flow | api+tested |
| A-08 | §6 | GET/POST /api/matters | matters viewset | Lawyer workbench | test_matters | api+tested |
| A-09 | §6 | GET/POST /api/matters/{id}/tasks | matters nested action | Lawyer workbench | test_matters | api+tested |
| A-10 | §6 | POST /api/documents/upload | documents viewset action | Document folders | test_documents | api+tested |
| A-11 | §6 | GET /api/documents/{id}/versions | documents viewset action | Document detail | test_documents | api+tested |
| A-12 | §6 | GET/POST /api/invoices | billing viewset | Invoices | test_invoices | api+tested |
| A-13 | §6 | GET /api/reports/overview | reports view | Dashboards | test_reports | api+tested |

## §7 Security and deployment
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| SEC-1 | §7 | Tenant isolation in every query | TenantScopedViewSetMixin | — | test_tenant_isolation | api+tested |
| SEC-2 | §7 | Django permission classes, object-level access | core.permissions | route guards | test_permissions | api+tested (object-level 404; note: sensitive-matter restriction covers documents only — see REVIEW) |
| SEC-3 | §7 | Secure password storage | Django PBKDF2/Argon2 hashers, validators | — | test_auth | api+tested |
| SEC-4 | §7 | CSRF/CORS configuration | corsheaders from env, CSRF_TRUSTED_ORIGINS | — | — | api+tested |
| SEC-5 | §7 | Upload file-type and size limits | settings UPLOAD_* + validators | upload widget | test_documents | api+tested |
| SEC-6 | §7 | Signed/private file access | signed download URLs (TimestampSigner) | download links | test_documents | api+tested |
| SEC-7 | §7 | Validation + structured error responses | core.exceptions handler | error toasts | test_errors | api+tested |
| SEC-8 | §7 | .env.example (no secrets) | backend/.env.example | frontend/.env.example | — | done |
| SEC-9 | §7 | Migrations | */migrations | — | — | done (migrations applied) |
| SEC-10 | §7 | Seed data | management command seed_demo | — | — | done (seed_demo / reset_demo, tested) |
| SEC-11 | §7 | Nginx config, Gunicorn service/container | deploy/ | — | — | done (deploy/nginx, gunicorn, systemd) |
| SEC-12 | §7 | HTTPS instructions, backup/restore, deployment guide | docs/DEPLOYMENT.md, deploy/backup.sh | — | — | done (docs/DEPLOYMENT.md, backup.sh/restore.sh) |

## §8 Integration boundary
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| INT-1 | §8 | Mock adapters for identity, SMS, payments, e-signature, RON — clearly labeled | core/adapters/* (is_demo=True) | "DEMO" badges | test_adapters | api+tested |
| INT-2 | §8 | No real national IDs / confidential documents in demo data | synthetic seed (DEMO-ID-xxxx), id_number_masked | — | — | done (synthetic DEMO-ID-xxxx, @example.com, generated PDFs) |

## §9 Acceptance scenarios
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| A1 | §9 | Client books appointment; staff confirms; calendar updates without double-booking | Appointment + ExclusionConstraint | Calendar | test_a1_booking | api+tested + UI + E2E (04 cross-user confirm) |
| A2 | §9 | Notary cannot complete act with pending ID or missing documents | complete action validation | Notary workbench | test_a2_complete_guard | api+tested + UI + E2E (02 Story A) |
| A3 | §9 | Completed journal entry has unique reference; cannot be silently edited/deleted | NotaryJournalEntry guards + trigger + unique (tenant, reference) | Journal | test_a3_journal | api+tested + UI |
| A4 | §9 | Legal officer opens matter, assigns tasks, uploads versioned files, closes after approvals | matters + documents | Lawyer workbench | test_a4_matter | api+tested + UI + E2E (03 Story B) |
| A5 | §9 | Unrelated firm user cannot view another tenant's clients/documents/matters/invoices | TenantScopedViewSetMixin | — | test_a5_isolation | api+tested + UI + E2E (05 isolation) |
| A6 | §9 | Invoice generated from services, paid in test mode, appears in financial reports | billing + reports | Invoices/Reports | test_a6_invoice | api+tested + UI + E2E (06 portal payment) |
| A7 | §9 | Client sees only own requests, files, status, messages | client-scoped querysets | Client portal | test_a7_client_scope | api+tested + UI + E2E (04/06 portal) |
| A8 | §9 | Admin filters audit events, exports basic operational report | /api/audit-events (+export) | Audit screen | test_a8_audit | api+tested + UI |

## §10 Submission package
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| SUB-1 | §10 | Repo with separate frontend/backend folders + meaningful commits | backend/, frontend/, git | — | — | done (history clean, PDF purged) |
| SUB-2 | §10 | README: architecture, setup, demo credentials, run commands, deployment | README.md | — | — | done (README.md) |
| SUB-3 | §10 | PostgreSQL schema/migrations + realistic synthetic seed | migrations, seed_demo | — | — | done (migrations + seed_demo) |
| SUB-4 | §10 | OpenAPI/Swagger or Postman collection with auth examples | drf-spectacular /api/docs/ | — | — | done (Swagger /api/docs/ 0 warnings, docs/openapi.yaml, docs/postman_collection.json) |
| SUB-5 | §10 | UI screenshots / clickable prototype + 5-10 min demo recording | — | screenshots | — | screenshots done (docs/screenshots/e2e, captured by Playwright); demo recording todo (owner) |
| SUB-6 | §10 | Automated tests: authorization, workflows, ≥4 critical API paths | pytest | — | all | done (53 backend tests, 89% coverage, 10 Playwright E2E incl. axe, query budgets, CI) |
| SUB-7 | §10 | Nginx config, environment template, evidence of running deployment | deploy/ | — | — | files done; running deployment evidence todo (owner) |
