# Progress report — final day (frontend)

Date: 2026-12-05 · Status: **every PDF §4 screen is built and loads real data. Backend 41/41 tests pass. Frontend typecheck and build pass with zero errors.**

## Step 0 — setup
- **Deploy SSH key:** `~/.ssh/omninotary_deploy` (ed25519, no passphrase). Public key:
  `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAINDKOv3RSrfQAMU0smGzLWq8CCSnyef7FbRN8UF/CDlz omninotary-deploy`
- **GitHub: ⚠ push failed.**
  - The branch is renamed to `main` and `origin` = https://github.com/captain-malik10/omninotary.git, but every push returns *"Repository not found"*.
  - Either the repo doesn't exist or the Windows credential manager's GitHub account can't see it, and `gh` isn't installed (D63).
  - All commits are local on `main`. History is verified clean: `docs/assignment.pdf` and `.env` are in no commit.
- **Swagger:** drf-spectacular-sidecar is set to `SIDECAR`, so Swagger assets are self-hosted (verified: `/api/docs/` loads `/static/drf_spectacular_sidecar/…`).
- **Database:** `backend/.env` still has an empty `DB_PASSWORD`, so I used the private PostgreSQL 18 cluster on 127.0.0.1:7001. `reset_demo --yes --reseed` gave fresh demo data for today, and pytest returned **41 passed**.

## Step 1 — branding (docs/BRANDING.md)
- **Logos:** the official OmniTeckno logo and mark (omniteckno.com) and the OmniOS icon (omnios.us), in `frontend/src/assets/brand/`.
- **Colours:** taken from omniteckno.com `main.css` and cross-checked with Pillow: `#00AEFF`, `#00BFFF`, `#38BDF8`, `#0047B8`, navy `#060B14`, `#0B1322` and `#1A2844`, plus success, warning and error.
- **Fonts:** Inter and Poppins, self-hosted with @fontsource.

## Step 2 — frontend foundation
- **Stack:** Vite 6, React 18 and TypeScript (strict), with Tailwind v4 brand tokens in `src/theme.css`, plus the requested libraries.
- **Auth:** the access token lives in memory and the refresh token in localStorage, with one silent refresh on 401. There are login, client registration (firm slug), accept-invite and forgot/reset pages, all branded.
- **Shell:** a role-based sidebar that becomes a drawer on mobile, a notification bell with unread count, a user menu, route guards, a role home redirect, and a "no legal validity" demo banner.
- **Components:**
  - Button, inputs, FileUpload (type and 10 MB check), Card, StatCard and StatusPill (one colour map for every status).
  - DataTable: search, sort, pagination, empty/loading/error states, and stacked cards on mobile.
  - Tabs, accessible Modal/Drawer, ConfirmDialog with a reason field, Timeline and DemoBadge (DEMO / TEST MODE).
  - **BlockedActionAlert**, which shows the 409 `{"error":{code,message,details}}` with every item in `details.missing`.
- **Backend additions:**
  - `?page_size=` (up to 500), used by the client-side tables.
  - `GET /api/public/{slug}/slots`, which merges free slots across notaries.

## Step 3 — screens (all commits are local)
| Priority | Screens |
|----------|---------|
| P1 Notary workbench | Today/pending/upcoming appointments with confirm (notary + fee), reschedule, reject, return-for-evidence and cancel (reasons required). ID-check queue with signed evidence preview and Verify / Reject (reason) / Simulate (DEMO). Acts: create from an appointment, attach or upload evidence, start, **Complete** (blocked alert, or success with the NJ reference and DEMO e-signature badge), correction. Read-only journal with linked corrections and snapshots. Document review. |
| P2 Lawyer workbench | Matter list with deadline and overdue strips. Matter detail tabs: overview with workflow actions (conflict check, assign lawyer, open, submit review, close with the blocked alert, archive), parties, conflict check run/resolve, tasks (priority, due date, comments, transitions, review approve/send back), deadlines, documents (folders, upload, versions, new version, preview/download), approvals, messages including internal notes, invoices. "My reviews & approvals" page. |
| P3 Firm admin dashboard | Stat cards plus recharts (appointments by status, revenue paid/refunded/net with a TEST MODE badge, notarial volume, workload per staff member), alerts, date filters and CSV export. Notaries and assistants get operational metrics without revenue. |
| P4 Client portal | Overview with status timeline and next steps; bookings via free slots, with cancel; identity upload and history; matters; documents with requested uploads and signed downloads; invoices with **Pay (TEST MODE)** and receipt download; messages; notifications. |
| P5 Public | `/` home, `/f/:slug` service directory with the appointment request form (slots, consent, up to 5 files), and a success page. |
| P6 | Week calendar per notary, coloured by status, with transitions and new appointment. Client intake (individual/business, consents) with list, search and detail. Template editor (fields, render, submit review, approve, export PDF). Staff invoices (lines from services with discount and tax, issue, pay test mode, refund, void). Reports and audit log (filters, CSV). Settings (profile, users and invitations, offices, services and pricing, availability, jurisdiction JSON). Platform tenants. Notifications page. |

## Step 4 — quality gates
- `npm run typecheck` reports **0 errors**, and `npm run build` succeeds (~1 MB JS, ~293 KB gzip).
- **Dev server:** `/` returns 200, a deep link like `/notary` returns 200 (SPA fallback), and `/api` is proxied to Django. Login through the proxy works.
- **Endpoints per role:** with the backend running, I verified through the API that every endpoint each main screen calls returns 200 for notary1 (13), lawyer1 (13), admin (14), client.d (13) and the platform admin (3). The public services and slots endpoints work too.
- **Isolation:** a Horizon admin sees only Horizon's 1 client, 1 matter and 1 invoice. A Benadir matter returns **404**, nothing leaks, and the audit log shows only Horizon's tenant.
- **Revenue:** notary1 gets `revenue_visible: false`.
- **Story A, through the same endpoints the UI uses:**
  1. Complete is refused with 409 `[identity_not_verified, missing_required_documents]`.
  2. Verify the ID, then upload the original document attached to the act.
  3. Complete succeeds as **NJ-2026-000028**, and the signed inline preview returns 200 `application/pdf`.
- **Story B:** MAT-2026-0004 opens. Closing MAT-2026-0005 is refused with 409 `[open_tasks, approvals_not_approved]`. After lawyer2 approves the task and the approval, it **closes**.
- **Portal payment:** the client pays a partially paid invoice in test mode and receives receipt `RCT-…`.
- Afterwards, the demo data was reset and reseeded so the stories are ready to show again.

## Not done / honest limitations
- **GitHub push.** Create the empty repo `captain-malik10/omninotary` (or grant access), then run `git push -u origin main`.
- **Live deployment:** not done, as instructed. The files and guide are ready.
- **Screenshots and the 5–10 minute recording:** not done.
- **Frontend tests:** there are no automated browser (E2E) tests. The UI was verified by strict typecheck, a production build and endpoint checks per role, not by clicking through a browser.
- **Minimal P6 screens:** no drag-and-drop calendar, no rich-text template editor, and previews open the signed URL in a new tab.
- **Your PostgreSQL on port 7000:** still not set up (`backend/.env` `DB_PASSWORD` is empty). Run `backend\scripts\setup_db.ps1`.

## Run it
```powershell
# terminal 1 — backend (after setup_db.ps1, or with ENV_FILE pointing at another .env)
cd backend; .\.venv\Scripts\python.exe manage.py runserver
# terminal 2 — frontend
cd frontend; npm install; npm run dev     # http://localhost:5173  (all demo passwords: Demo@12345)
```
