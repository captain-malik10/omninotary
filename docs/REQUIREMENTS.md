# Requirements traceability (source: docs/assignment.pdf)

Status legend: `todo` · `models` (data model done) · `api` (endpoint done) · `ui` (screen done) · `tested` · `done`.
Parts: P1 = foundation + models, P2 = business APIs + seed + tests, P3 = frontend + deployment.

## §2 Actors and permissions
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| R-2.1 | §2 | Platform admin: tenants, plans, audit oversight, global settings | accounts.Tenant (plan, jurisdiction_settings), IsPlatformAdmin, /api/audit-events (all tenants) | Platform settings screen | test_permissions | models |
| R-2.2 | §2 | Firm admin: offices, employees, services, pricing, templates, permissions | Office, User, Invitation, Service, Template; IsFirmAdmin | Admin dashboard/settings | test_permissions | models |
| R-2.3 | §2 | Notary: accept appointments, review ID evidence, conduct acts, journal, issue records | Appointment, IdentityCheck, NotarialAct, NotaryJournalEntry; IsNotary | Notary workbench | test_notary_flow | models |
| R-2.4 | §2 | Lawyer: matters, clients, tasks, documents, hearings, billing | LegalMatter, MatterTask, Deadline, Document, Invoice; IsLawyer | Lawyer workbench | test_matters | models |
| R-2.5 | §2 | Assistant: schedule, intake, collect documents, update non-restricted tasks | role `assistant`, IsStaff; restricted-task check | Calendar / intake | test_permissions | models |
| R-2.6 | §2 | Client: request service, upload, follow status, pay, download permitted files | role `client`, client-scoped querysets | Client portal | test_client_isolation | models |

## §3 Core business logic
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| R-3.1 | §3 Notary flow | Client selects service + location/mode, requests appointment with files | Appointment(mode, office), DocumentRequest/Document | Public directory + request form | test_appointments | models |
| R-3.2 | §3 | Staff confirms availability and fee | Appointment.fee, status confirmed, Availability, exclusion constraint | Calendar | test_appointments | models |
| R-3.3 | §3 | Notary checks identity + required docs | IdentityCheck, Service.required_documents | Notary workbench | test_notary_flow | models |
| R-3.4 | §3 | Record act type, date, participants, evidence, outcome | NotarialAct(act_type, parties, evidence, outcome, completed_at) | Act form | test_notary_flow | models |
| R-3.5 | §3 | Final document stored with verifiable record + immutable audit trail | DocumentVersion.sha256, NotaryJournalEntry (append-only), AuditEvent | Journal view | test_journal_immutable | models |
| R-3.6 | §3 | Request may be rejected, rescheduled, returned for missing evidence | Appointment.status (+status_reason) | Notary workbench | test_appointments | models |
| R-3.7 | §3 Legal flow | Intake → conflict check → matter → lawyer → tasks/milestones/docs → approval → invoice → closure/archive | LegalMatter.status, ConflictCheck, MatterTask, Deadline, Approval, Invoice | Lawyer workbench | test_matter_flow | models |
| R-3.8 | §3 | Only authorized staff access sensitive matter files | Document.is_sensitive, visibility; object permissions | — | test_document_access | models |
| R-3.9 | §3 Rules | No completed act without verified ID, authorized notary, required evidence | NotarialAct complete action validation | — | test_notary_flow | todo |
| R-3.10 | §3 Rules | Corrections create a new version, never overwrite | NotaryJournalEntry(entry_type correction, supersedes), DocumentVersion | — | test_journal_immutable | models |
| R-3.11 | §3 Rules | Jurisdiction-dependent rules configurable; no legal-validity claim | Tenant.jurisdiction_settings, SignatureRecord.legally_compliant=False, is_demo | Disclaimer banners | — | models |

## Page 2 — Mandatory features
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| F-01 | p2 Auth & tenancy | Registration/invitation, login/logout, password reset, firm separation, roles, permission checks | accounts: /api/auth/*, Invitation, TenantScopedViewSetMixin, core.permissions | Login, register, accept invite, reset | test_auth | api |
| F-02 | p2 Client intake | Individual/business profiles, contacts, ID status, consent, linked matters | clients.Client, ClientConsent; LegalMatter.client | Intake screen | test_clients | models |
| F-03 | p2 Appointments | Availability, service selection, booking, confirmation, rescheduling, cancellation, reminders | scheduling.*, comms.Notification | Calendar | test_appointments | models |
| F-04 | p2 Service catalog | Affidavits, acknowledgments, certified copies, witnessing, configurable types | Service.category (+ other), tenant-configurable | Public directory | test_services | models |
| F-05 | p2 Identity verification | Upload ID evidence, review state, reviewer/time, expiry, rejection reason, simulated | IdentityCheck, core.adapters.identity | ID check review | test_identity | models |
| F-06 | p2 Document management | Upload, tag, search, preview, versions, access restrictions, secure download | Document(tags, visibility, is_sensitive), DocumentVersion(sha256) | Document folders | test_documents | models |
| F-07 | p2 Notarial journal | Sequential reference, act type, parties, timestamp, status, location, notary, evidence, audit history | NotaryJournalEntry, JournalSequence, NotarialAct | Act journal | test_journal | models |
| F-08 | p2 Templates | Template fields, draft generation, review, approval, final PDF export | Template(fields, body, status), Approval, reportlab | Template editor | test_templates | models |
| F-09 | p2 Signature/seal | Signature + seal metadata; demo vs legally compliant | SignatureRecord(is_demo, legally_compliant, seal_identifier) | Act detail | test_signatures | models |
| F-10 | p2 Legal matters | Matter number, category, client, lawyer, status, notes, tasks, dates, closure | LegalMatter | Matters list/detail | test_matters | models |
| F-11 | p2 Conflicts & deadlines | Conflict search, resolution, deadlines, reminders | ConflictCheck, Deadline(remind_days_before) | Matter detail | test_conflicts | models |
| F-12 | p2 Tasks & workflow | Assignment, priority, due date, comments, review steps, completion checks | MatterTask(requires_review, reviewer), TaskComment | Task board | test_tasks | models |
| F-13 | p2 Fees & invoicing | Pricing, invoices, discounts/tax, receipts, payment status, refunds | Service(base_price, tax_rate), Invoice, InvoiceLine, Payment(kind refund) | Invoices | test_invoices | models |
| F-14 | p2 Client portal & comms | Status timeline, secure messages, requested uploads, notifications, downloads | Message, Notification, DocumentRequest, AuditEvent timeline | Client portal | test_portal | models |
| F-15 | p2 Reports & dashboards | Appointments, pending verification, matters, revenue, overdue tasks, notarial volume, exports | /api/reports/overview (+ CSV) | Dashboards/reports | test_reports | todo |
| F-16 | p2 Security & audit | Object-level permissions, HTTPS, validation, rate limits, activity logs, backups | permissions, throttling, AuditEvent, /api/audit-events, deploy/backup | Audit screen | test_audit | api |

## §4 Required prototype screens
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| S-1 | §4 | Public service directory + appointment request form | /api/services (public), /api/appointments | PublicServices, RequestForm | e2e/manual | todo |
| S-2 | §4 | Firm admin dashboard: workload, revenue, alerts | /api/reports/overview | AdminDashboard | manual | todo |
| S-3 | §4 | Notary workbench: pending requests, ID checks, act journal, document review | appointments, identity-checks, notarial-acts, journal | NotaryWorkbench | manual | todo |
| S-4 | §4 | Lawyer workbench: matters, deadlines, tasks, document folders | matters, deadlines, tasks, documents | LawyerWorkbench | manual | todo |
| S-5 | §4 | Client portal: bookings, matters, invoices, messages, downloads | client-scoped endpoints | ClientPortal | manual | todo |
| S-6 | §4 | Calendar, intake, document editor/template screen, reporting, user settings | various | Calendar, Intake, TemplateEditor, Reports, Settings | manual | todo |

## §5 Entities
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| E-01 | §5 | Tenant | accounts.Tenant | — | — | models |
| E-02 | §5 | Office | accounts.Office | — | — | models |
| E-03 | §5 | User | accounts.User | — | — | models |
| E-04 | §5 | Role | accounts.Role (D3) | — | — | models |
| E-05 | §5 | Client | clients.Client | — | — | models |
| E-06 | §5 | ClientConsent | clients.ClientConsent | — | — | models |
| E-07 | §5 | IdentityCheck | clients.IdentityCheck | — | — | models |
| E-08 | §5 | Service | scheduling.Service | — | — | models |
| E-09 | §5 | Appointment | scheduling.Appointment | — | — | models |
| E-10 | §5 | NotarialAct | notary.NotarialAct | — | — | models |
| E-11 | §5 | NotaryJournalEntry | notary.NotaryJournalEntry | — | — | models |
| E-12 | §5 | LegalMatter | matters.LegalMatter | — | — | models |
| E-13 | §5 | MatterParty | matters.MatterParty | — | — | models |
| E-14 | §5 | ConflictCheck | matters.ConflictCheck | — | — | models |
| E-15 | §5 | MatterTask | matters.MatterTask | — | — | models |
| E-16 | §5 | Deadline | matters.Deadline | — | — | models |
| E-17 | §5 | Document | documents.Document | — | — | models |
| E-18 | §5 | DocumentVersion | documents.DocumentVersion | — | — | models |
| E-19 | §5 | Template | documents.Template | — | — | models |
| E-20 | §5 | Approval | matters.Approval | — | — | models |
| E-21 | §5 | SignatureRecord | notary.SignatureRecord | — | — | models |
| E-22 | §5 | Invoice | billing.Invoice | — | — | models |
| E-23 | §5 | InvoiceLine | billing.InvoiceLine | — | — | models |
| E-24 | §5 | Payment | billing.Payment | — | — | models |
| E-25 | §5 | Message | comms.Message | — | — | models |
| E-26 | §5 | Notification | comms.Notification | — | — | models |
| E-27 | §5 | AuditEvent | audit.AuditEvent | — | — | models |
| E-28 | §5 | created_at, updated_at, tenant ownership | core.TimeStampedModel / TenantOwnedModel | — | — | models |

## §6 API contract
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| A-01 | §6 | POST /api/auth/login | accounts.views.LoginView | Login | test_auth | api |
| A-02 | §6 | GET/POST /api/clients | clients viewset | Intake | test_clients | todo |
| A-03 | §6 | GET/POST /api/appointments | scheduling viewset | Calendar/Request form | test_appointments | todo |
| A-04 | §6 | PATCH /api/appointments/{id} | scheduling viewset | Calendar | test_appointments | todo |
| A-05 | §6 | POST /api/identity-checks/{id}/review | clients IdentityCheck viewset action | Notary workbench | test_identity | todo |
| A-06 | §6 | GET/POST /api/notarial-acts | notary viewset | Notary workbench | test_notary_flow | todo |
| A-07 | §6 | POST /api/notarial-acts/{id}/complete | notary viewset action | Notary workbench | test_notary_flow | todo |
| A-08 | §6 | GET/POST /api/matters | matters viewset | Lawyer workbench | test_matters | todo |
| A-09 | §6 | GET/POST /api/matters/{id}/tasks | matters nested action | Lawyer workbench | test_matters | todo |
| A-10 | §6 | POST /api/documents/upload | documents viewset action | Document folders | test_documents | todo |
| A-11 | §6 | GET /api/documents/{id}/versions | documents viewset action | Document detail | test_documents | todo |
| A-12 | §6 | GET/POST /api/invoices | billing viewset | Invoices | test_invoices | todo |
| A-13 | §6 | GET /api/reports/overview | reports view | Dashboards | test_reports | todo |

## §7 Security and deployment
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| SEC-1 | §7 | Tenant isolation in every query | TenantScopedViewSetMixin | — | test_tenant_isolation | api |
| SEC-2 | §7 | Django permission classes, object-level access | core.permissions | route guards | test_permissions | api |
| SEC-3 | §7 | Secure password storage | Django PBKDF2/Argon2 hashers, validators | — | test_auth | api |
| SEC-4 | §7 | CSRF/CORS configuration | corsheaders from env, CSRF_TRUSTED_ORIGINS | — | — | api |
| SEC-5 | §7 | Upload file-type and size limits | settings UPLOAD_* + validators | upload widget | test_documents | todo |
| SEC-6 | §7 | Signed/private file access | signed download URLs (TimestampSigner) | download links | test_documents | todo |
| SEC-7 | §7 | Validation + structured error responses | core.exceptions handler | error toasts | test_errors | api |
| SEC-8 | §7 | .env.example (no secrets) | backend/.env.example | frontend/.env.example | — | api |
| SEC-9 | §7 | Migrations | */migrations | — | — | models |
| SEC-10 | §7 | Seed data | management command seed_demo | — | — | todo |
| SEC-11 | §7 | Nginx config, Gunicorn service/container | deploy/ | — | — | todo |
| SEC-12 | §7 | HTTPS instructions, backup/restore, deployment guide | docs/DEPLOYMENT.md, deploy/backup.sh | — | — | todo |

## §8 Integration boundary
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| INT-1 | §8 | Mock adapters for identity, SMS, payments, e-signature, RON — clearly labeled | core/adapters/* (is_demo=True) | "DEMO" badges | test_adapters | api |
| INT-2 | §8 | No real national IDs / confidential documents in demo data | synthetic seed (DEMO-ID-xxxx), id_number_masked | — | — | todo |

## §9 Acceptance scenarios
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| A1 | §9 | Client books appointment; staff confirms; calendar updates without double-booking | Appointment + ExclusionConstraint | Calendar | test_a1_booking | models |
| A2 | §9 | Notary cannot complete act with pending ID or missing documents | complete action validation | Notary workbench | test_a2_complete_guard | todo |
| A3 | §9 | Completed journal entry has unique reference; cannot be silently edited/deleted | NotaryJournalEntry guards + trigger + unique (tenant, reference) | Journal | test_a3_journal | models |
| A4 | §9 | Legal officer opens matter, assigns tasks, uploads versioned files, closes after approvals | matters + documents | Lawyer workbench | test_a4_matter | todo |
| A5 | §9 | Unrelated firm user cannot view another tenant's clients/documents/matters/invoices | TenantScopedViewSetMixin | — | test_a5_isolation | todo |
| A6 | §9 | Invoice generated from services, paid in test mode, appears in financial reports | billing + reports | Invoices/Reports | test_a6_invoice | todo |
| A7 | §9 | Client sees only own requests, files, status, messages | client-scoped querysets | Client portal | test_a7_client_scope | todo |
| A8 | §9 | Admin filters audit events, exports basic operational report | /api/audit-events (+export) | Audit screen | test_a8_audit | api |

## §10 Submission package
| ID | PDF section | Requirement | Backend | Frontend | Test | Status |
|----|-------------|-------------|---------|----------|------|--------|
| SUB-1 | §10 | Repo with separate frontend/backend folders + meaningful commits | backend/, frontend/, git | — | — | api |
| SUB-2 | §10 | README: architecture, setup, demo credentials, run commands, deployment | README.md | — | — | todo |
| SUB-3 | §10 | PostgreSQL schema/migrations + realistic synthetic seed | migrations, seed_demo | — | — | models |
| SUB-4 | §10 | OpenAPI/Swagger or Postman collection with auth examples | drf-spectacular /api/docs/ | — | — | api |
| SUB-5 | §10 | UI screenshots / clickable prototype + 5-10 min demo recording | — | screenshots | — | todo (owner) |
| SUB-6 | §10 | Automated tests: authorization, workflows, ≥4 critical API paths | pytest | — | all | todo |
| SUB-7 | §10 | Nginx config, environment template, evidence of running deployment | deploy/ | — | — | todo |
