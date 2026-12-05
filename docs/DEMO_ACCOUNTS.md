# Demo accounts & video walkthrough

All data is **synthetic**: `@example.com` emails, identity numbers `DEMO-ID-0001…`, ReportLab-generated PDFs marked
"DEMO", no real people or documents. Mock integrations (identity verification, SMS, payments, e-signature) are labelled
DEMO / TEST MODE and **no legal validity is claimed**.

**Password for every account: `Demo@12345`**

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py seed_demo              # create
.\.venv\Scripts\python.exe manage.py reset_demo --yes --reseed   # wipe the demo tenants and recreate (needs ALLOW_DEMO_RESET=True)
```

## Accounts

| Role | Tenant | Name | Email |
|------|--------|------|-------|
| platform_admin | — (all tenants) | Platform Administrator (Demo) | platform.admin@example.com |
| firm_admin | Benadir Notary & Law Chambers (`benadir`) | Faisal Admin (Demo) | admin@benadir.example.com |
| notary | Benadir | Notary Asha Demo | notary1@benadir.example.com |
| notary | Benadir | Notary Yusuf Demo | notary2@benadir.example.com |
| lawyer | Benadir | Advocate Hodan Demo (responsible lawyer) | lawyer1@benadir.example.com |
| lawyer | Benadir | Senior Partner Omar Demo (reviewer / approver) | lawyer2@benadir.example.com |
| assistant | Benadir | Assistant Layla Demo | assistant@benadir.example.com |
| client | Benadir | Demo Client A (Story A) | client.a@benadir.example.com |
| client | Benadir | Demo Client B (Story B1) | client.b@benadir.example.com |
| client | Benadir | Demo Client C | client.c@benadir.example.com |
| client | Benadir | Demo Client D — Kaah Trading Co. (Demo) (Story B2) | client.d@benadir.example.com |
| firm_admin | Horizon Legal Partners (`horizon`) | Horizon Admin (Demo) | admin@horizon.example.com |
| notary | Horizon | Horizon Notary (Demo) | notary@horizon.example.com |
| lawyer | Horizon | Horizon Lawyer (Demo) | lawyer@horizon.example.com |
| client | Horizon | Horizon Demo Client | client@horizon.example.com |

## What the seed contains (Benadir)
- **Office:** Mogadishu Main Office (Africa/Mogadishu), with a Sat–Thu working week, 08:00–16:00 for both notaries.
- **Services (USD):**

  | Service | Price | Tax | Required documents |
  |---------|-------|-----|--------------------|
  | Affidavit | 25.00 | 5% | identity, original |
  | Acknowledgment | 30.00 | 5% | identity, original |
  | Certified true copy | 10.00 | 0% | original |
  | Witnessing | 20.00 | 5% | identity |
  | **Land title transfer attestation (Benadir)** (configurable local type) | 75.00 | 5% | identity, original, supporting |
  | Legal consultation (per hour) | 40.00 | 5% | none |

- **Clients:**
  - 19 Benadir clients (individual and business), each with consents. Horizon has one more, for 20 in total.
  - Identity checks in every state: verified, **pending** (Demo Client A + 2 others), **rejected** with a reason (2), **expired** (2), and some clients with no check.
- **Appointments:**
  - 63 in total, from the last 30 days to the next 14, covering every status: requested, confirmed, rescheduled, cancelled, rejected, returned_for_evidence and completed.
  - 25 completed appointments each have a notarial act, journal entries **NJ-2026-000001 … 000026**, a demo e-signature record and a seal-metadata record.
  - **NJ-2026-000027** is a correction entry that supersedes NJ-2026-000002.
- **Matters:**
  - 7 matters: archived, closed, open (with an **overdue deadline** and an overdue task), Story B1, Story B2, intake, and one with a resolved conflict.
  - Matter documents have versions v1 and v2, and there are secure messages, including an internal note that clients never see.
- **Invoices:**
  - 11 invoices: paid (client pays in the portal, test mode), **partially paid**, unpaid and **overdue**, unpaid (Story A fee), **refunded**, five more paid ones (revenue history), and a draft.
  - Every payment has a receipt PDF.
- **Other:** document requests (one open, one fulfilled), templates (an approved affidavit template and a draft power of attorney), notifications, and a realistic audit trail.

Horizon has one client, matter, document, invoice and appointment, so you can show that Benadir users never see them.

---

## Story A — notary: blocked completion → verify → complete (≈ 3 min)

**Setup in the seed:**
- Demo Client A has a **confirmed** *Affidavit* appointment today at 11:00 with Notary Asha. On a Friday it moves to tomorrow.
- The notarial act is *in progress*.
- The identity check is **PENDING** (passport DEMO-ID-…). ID evidence is attached; the **original document is missing**.

**UI click path** (frontend: `http://localhost:5173`, or the deployed domain):
1. Log in as **notary1@benadir.example.com**. You land on the **Notary workbench**.
2. On the **Appointments** tab, choose *Today*: Demo Client A's *Affidavit* is **Confirmed**.
3. Open the **Notarial acts** tab, filter to *In progress*, open Demo Client A's act and click **Complete act**.
   The red **blocked-action alert** lists "Client identity is not verified (status: pending)" and "Missing required evidence: original_document."
4. Open the **ID checks** tab (pending queue). On Demo Client A's passport row, click **Preview evidence**, which opens a 5-minute signed link, then **Verify**. Alternatives are **Reject** (reason required) and **Simulate (DEMO)**.
5. Back in the act, click **Upload new evidence**, choose any small PDF, and keep the category *Original document*. It appears under Evidence.
6. Click **Complete act**. A green panel shows journal reference **NJ-2026-000028** and the *DEMO* e-signature badge (`legally_compliant = false`), and the appointment becomes *Completed*.
7. The **Act journal** tab is read-only. Click an entry to see its frozen snapshot; NJ-2026-000027 is a correction that supersedes 000002.
8. Optionally, log in as **client.a@benadir.example.com** and open **Overview**: the status timeline shows appointment confirmed → identity verified → act completed.

**Same flow through the API** (works today in Swagger at `/api/docs/`):
```
POST /api/auth/login                          {"email":"notary1@benadir.example.com","password":"Demo@12345"}
GET  /api/notarial-acts?status=in_progress    → act id
POST /api/notarial-acts/{act}/complete        → 409 act_completion_blocked [identity_not_verified, missing_required_documents]
GET  /api/identity-checks?status=pending      → Demo Client A's check id
POST /api/identity-checks/{id}/review         {"decision":"verify"}
POST /api/documents/upload  (multipart)       file=<pdf>, category=original_document, act=<act id>
POST /api/notarial-acts/{act}/complete        → 200, journal_entry.reference = NJ-2026-000028
```

## Story B — legal: open a matter, then close another after review & approval (≈ 4 min)

**Setup in the seed:**
- **B1 · MAT-2026-0004** "Demo Client B — commercial lease dispute" is in **conflict_check**. Its latest conflict check is *clear* and a responsible lawyer is assigned, so it is ready to open.
- **B2 · MAT-2026-0005** "Kaah Trading Co. — distribution agreement" is **in_review**:
  - 3 tasks are done. One task, *Prepare final agreement for signature* (urgent), is **awaiting review** by Senior Partner Omar.
  - One **approval** (*Approve final distribution agreement (v2)*) is pending for Omar.
  - The contract has **v1 and v2**, there is a milestone deadline, and messages with the client.

**UI click path:**
1. Log in as **lawyer1@benadir.example.com**. You land on the **Lawyer workbench** (deadlines, overdue tasks and the matter list).
2. Open **MAT-2026-0004**. On **Overview**, the latest conflict check is *clear* (see the **Conflict check** tab) and the responsible lawyer is Advocate Hodan. Click **Open matter** and the status becomes **open**.
3. Open **MAT-2026-0005** and click **Close matter**, then confirm. The blocked-action alert lists "1 task(s) are not done" and "1 approval(s) are not approved."
4. On the **Documents** tab (folder *Contracts*), click the **v2** button on *Exclusive Distribution Agreement* to see the version history: v2 and v1, each with a SHA-256. Use **Preview** and **Download** for signed links, or **New version** to add v3.
5. Sign out (user menu), then log in as **lawyer2@benadir.example.com** and open **My reviews & approvals**.
   - **Tasks awaiting my review**: *Prepare final agreement for signature* → **Approve**.
   - **My approvals**: *Approve final distribution agreement (v2)* → **Approve**.
6. Log in again as lawyer1, open MAT-2026-0005 and click **Close matter** with closure notes. The status becomes **closed** and **Archive** appears.
7. Optionally, show the **dashboard** as admin@benadir.example.com:
   - workload per staff member and the overdue task and deadline on MAT-2026-0003;
   - pending verifications and revenue (paid, refunded, net, in test mode);
   - **Export CSV**, then **Audit log** filtered by action `matter.`.

**Same flow through the API:**
```
POST /api/matters/{MAT-2026-0004 id}/open                     (lawyer1) → 200 open
POST /api/matters/{MAT-2026-0005 id}/close                    (lawyer1) → 409 matter_close_blocked
GET  /api/documents/{contract id}/versions                    → [v2, v1]
POST /api/tasks/{task id}/review   {"decision":"approve"}     (lawyer2)
POST /api/approvals/{approval id}/approve {"comment":"OK"}    (lawyer2)
POST /api/matters/{MAT-2026-0005 id}/close {"closure_notes":"Signed."}  (lawyer1) → 200 closed
```

## Extra beats for the video
- **Tenant isolation:** log in as admin@horizon.example.com. You see one client and one matter; Benadir's data is invisible, and Benadir ids return 404.
- **Client portal:** log in as client.d@benadir.example.com to see the matter, v2 contract (client-visible), a partially paid invoice (pay the rest in **test mode**, which produces a receipt PDF) and messages. The internal note stays hidden.
- **Double booking:** as the assistant, try to confirm a requested appointment for a notary who already has a confirmed appointment at that time. The answer is 409 `double_booking`.
- **Revenue visibility:** notary and assistant dashboards show operational metrics only, with no revenue.
