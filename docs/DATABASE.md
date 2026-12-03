# Database design (PostgreSQL)

All PDF §5 entities are implemented, plus the supporting tables Invitation, Availability, JournalSequence,
ReferenceSequence, TaskComment and DocumentRequest. Every business table has `tenant_id`, `created_at` and `updated_at`.

## Entity–relationship diagram

```mermaid
erDiagram
    TENANT ||--o{ OFFICE : has
    TENANT ||--o{ USER : employs
    ROLE ||--o{ USER : "role (PK = code)"
    OFFICE ||--o{ USER : "works at"
    TENANT ||--o{ INVITATION : issues

    TENANT ||--o{ CLIENT : owns
    USER |o--o| CLIENT : "portal_user"
    CLIENT ||--o{ CLIENT_CONSENT : gives
    CLIENT ||--o{ IDENTITY_CHECK : "verified by"
    DOCUMENT |o--o{ IDENTITY_CHECK : "evidence"
    USER |o--o{ IDENTITY_CHECK : "reviewer"

    TENANT ||--o{ SERVICE : offers
    USER ||--o{ AVAILABILITY : "notary windows"
    OFFICE ||--o{ AVAILABILITY : at
    CLIENT ||--o{ APPOINTMENT : books
    SERVICE ||--o{ APPOINTMENT : for
    USER |o--o{ APPOINTMENT : "notary"
    OFFICE |o--o{ APPOINTMENT : at

    APPOINTMENT |o--o{ NOTARIAL_ACT : performs
    CLIENT ||--o{ NOTARIAL_ACT : "for"
    USER ||--o{ NOTARIAL_ACT : "notary"
    NOTARIAL_ACT }o--o{ DOCUMENT : "evidence (M2M)"
    NOTARIAL_ACT ||--o{ NOTARY_JOURNAL_ENTRY : "recorded in"
    NOTARY_JOURNAL_ENTRY |o--o{ NOTARY_JOURNAL_ENTRY : "supersedes"
    TENANT ||--o{ JOURNAL_SEQUENCE : "per year"
    NOTARIAL_ACT |o--o{ SIGNATURE_RECORD : "signatures / seals"
    DOCUMENT |o--o{ SIGNATURE_RECORD : "signed document"

    CLIENT ||--o{ LEGAL_MATTER : "linked matters"
    USER |o--o{ LEGAL_MATTER : "responsible lawyer"
    LEGAL_MATTER }o--o{ USER : "team (M2M)"
    LEGAL_MATTER ||--o{ MATTER_PARTY : involves
    LEGAL_MATTER |o--o{ CONFLICT_CHECK : "checked by"
    LEGAL_MATTER ||--o{ MATTER_TASK : has
    MATTER_TASK ||--o{ TASK_COMMENT : has
    LEGAL_MATTER ||--o{ DEADLINE : has
    LEGAL_MATTER |o--o{ APPROVAL : requires
    DOCUMENT |o--o{ APPROVAL : "subject"
    TEMPLATE |o--o{ APPROVAL : "subject"

    CLIENT |o--o{ DOCUMENT : owns
    LEGAL_MATTER |o--o{ DOCUMENT : "folder"
    DOCUMENT ||--o{ DOCUMENT_VERSION : "immutable versions"
    CLIENT ||--o{ DOCUMENT_REQUEST : "asked to upload"
    DOCUMENT |o--o{ DOCUMENT_REQUEST : "fulfilled by"
    TENANT ||--o{ TEMPLATE : owns

    CLIENT ||--o{ INVOICE : billed
    LEGAL_MATTER |o--o{ INVOICE : "for matter"
    APPOINTMENT |o--o{ INVOICE : "for appointment"
    INVOICE ||--o{ INVOICE_LINE : contains
    SERVICE |o--o{ INVOICE_LINE : priced
    INVOICE ||--o{ PAYMENT : "payments / refunds"
    PAYMENT |o--o{ PAYMENT : "refund_of"
    DOCUMENT |o--o{ PAYMENT : "receipt PDF"
    TENANT ||--o{ REFERENCE_SEQUENCE : "MAT / INV / RCT"

    CLIENT ||--o{ MESSAGE : "secure thread"
    USER ||--o{ MESSAGE : sends
    USER ||--o{ NOTIFICATION : receives
    TENANT |o--o{ AUDIT_EVENT : logs
    USER |o--o{ AUDIT_EVENT : actor

    TENANT {
        bigint id PK
        string slug UK
        string plan
        jsonb jurisdiction_settings
        bool is_active
    }
    USER {
        bigint id PK
        string email UK
        string role_id FK
        bigint tenant_id FK "NULL = platform admin"
    }
    CLIENT {
        bigint id PK
        bigint tenant_id FK
        string client_type
        string identification_status
        bigint portal_user_id FK
    }
    IDENTITY_CHECK {
        bigint id PK
        string id_number_masked
        string status
        string method
        timestamptz expires_at
        bool is_demo
    }
    APPOINTMENT {
        bigint id PK
        bigint notary_id FK
        timestamptz start_at
        timestamptz end_at
        string status
        decimal fee
    }
    NOTARIAL_ACT {
        bigint id PK
        string act_type
        string status
        jsonb parties
        timestamptz completed_at
    }
    NOTARY_JOURNAL_ENTRY {
        bigint id PK
        string reference "UK per tenant NJ-YYYY-000001"
        int sequence_number
        string entry_type
        jsonb snapshot
    }
    SIGNATURE_RECORD {
        bigint id PK
        string signature_type
        string seal_identifier
        bool is_demo
        bool legally_compliant
    }
    LEGAL_MATTER {
        bigint id PK
        string matter_number "UK per tenant MAT-YYYY-0001"
        string status
        bool is_sensitive
    }
    MATTER_TASK {
        bigint id PK
        string priority
        smallint priority_rank
        date due_date
        string status
        bool requires_review
        bool is_restricted
    }
    DOCUMENT {
        bigint id PK
        string category
        text_array tags
        string visibility
        bool is_sensitive
        int current_version_number
    }
    DOCUMENT_VERSION {
        bigint id PK
        int version_number "UK per document"
        string sha256
        string mime_type
        bigint size_bytes
    }
    INVOICE {
        bigint id PK
        string invoice_number "UK per tenant"
        string status
        decimal subtotal
        decimal discount_total
        decimal tax_total
        decimal total
        decimal amount_paid
    }
    PAYMENT {
        bigint id PK
        string kind
        string status
        decimal amount
        string provider "DEMO"
        string receipt_number
        bool is_test_mode
    }
    AUDIT_EVENT {
        bigint id PK
        string action
        string object_type
        string object_id
        jsonb metadata
        inet ip_address
    }
```

## Multi-tenancy
- **Shared schema:** every business row has `tenant_id`, inherited from `core.models.TenantOwnedModel`.
- **Reads:** `core.mixins.TenantScopedViewSetMixin` filters every queryset by `request.user.tenant_id`. Clients are further restricted to their own records, and the platform admin sees all tenants (optionally narrowed with `?tenant=`).
- **Writes:** `core.serializers.TenantModelSerializer` makes `tenant` read-only and limits every foreign-key choice to the caller's tenant, so ids from another firm fail validation.
- **Numbering:** human references are unique **per tenant**: (tenant, matter_number), (tenant, invoice_number), (tenant, reference). They come from row-locked counters (`JournalSequence`, `ReferenceSequence`).

## Double-booking guard (exclusion constraint)
```sql
CREATE EXTENSION btree_gist;   -- migration core/0001
ALTER TABLE scheduling_appointment ADD CONSTRAINT appointment_no_notary_overlap
  EXCLUDE USING gist (notary_id WITH =, tstzrange(start_at, end_at) WITH &&)
  WHERE (notary_id IS NOT NULL AND status IN ('confirmed', 'rescheduled'));
```
- The service layer checks for overlaps first and returns 409 `double_booking`.
- The constraint is the race-proof backstop: an `IntegrityError` naming the constraint is also translated into the same 409.
- `requested` appointments may overlap until staff confirm one of them.
- Also enforced: `end_at > start_at` (check constraint).

## Append-only notary journal (trigger)
```sql
CREATE TRIGGER notary_journal_immutable  BEFORE UPDATE OR DELETE ON notary_notaryjournalentry
  FOR EACH ROW EXECUTE FUNCTION notary_journal_block_modification();
CREATE TRIGGER notary_journal_no_truncate BEFORE TRUNCATE ON notary_notaryjournalentry
  FOR EACH STATEMENT EXECUTE FUNCTION notary_journal_block_modification();
```
- **Database:** the function raises `integrity_constraint_violation` ("append-only … Record a correction entry instead"). This applies even to raw SQL and to the postgres superuser.
- **Python guards:** `save()` refuses updates, `delete()` refuses, and the custom QuerySet blocks `.update()` and `.delete()`.
- **Corrections:** a new row with `entry_type='correction'` and `supersedes_id`. A check constraint enforces that a correction has `supersedes` set and an original does not.
- **Demo reset exception** (DECISIONS D54): DELETE is allowed only inside the single transaction of `manage.py reset_demo`, which runs `SET LOCAL omninotary.demo_reset = 'on'` and is gated by `ALLOW_DEMO_RESET=True` and `--yes`. UPDATE and TRUNCATE are never allowed.
- **Tests:** they run in rollback transactions only, never `transaction=True`, because Django's `flush` would hit the TRUNCATE trigger.

## Other integrity rules
- **SignatureRecord:**
  - A `demo_esignature` can never be `legally_compliant` (check constraint).
  - A record must reference an act or a document.
- **Approval:** needs a matter, a document or a template.
- **DocumentVersion:** (document, version_number) is unique, and versions are only appended, carrying a sha256 for verification.
- **AuditEvent:** append-only at model level; the read API is read-only.
- **Money:** `numeric(12,2)` and rates `numeric(5,2)`. Totals are computed on the server with ROUND_HALF_UP.

## Migrations
- **Location:** `backend/*/migrations`.
- **Hand-written:**
  - `core 0001_btree_gist`
  - `accounts 0002_seed_roles`
  - `notary 0003_journal_immutable_trigger`
  - `notary 0004_journal_trigger_demo_reset`
- **Applying:** `python manage.py migrate`. CI applies them on PostgreSQL 16 and checks that the constraint and the trigger exist.
