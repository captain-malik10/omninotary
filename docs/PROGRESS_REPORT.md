# Progress report â€” security & business-rule fixes (2026-12-05, before 15:30 EAT)

**Status:** four fixes from `docs/REVIEW_NEXT_STEPS.md` are committed, with tests (not pushed). All runs used your real PostgreSQL on port 7000.

| Fix | What | Tests |
|-----|------|-------|
| 1 (D74) | **Proxy-aware client IP.**<br>â€¢ `core/net.py` trusts `X-Forwarded-For` only from `TRUSTED_PROXIES` (last entry), otherwise uses `REMOTE_ADDR`.<br>â€¢ All throttles and the audit log use it.<br>â€¢ `NUM_PROXIES=1`, and Nginx overwrites `X-Forwarded-For` with `$remote_addr`. | Forged `X-Forwarded-For` still gets 429 (direct and behind the proxy); audit IP ignores a forged header |
| 2 (D75) | **Act completion and reassignment.**<br>â€¢ Completion uses the client's **latest** identity check.<br>â€¢ The act's notary is read-only for notaries; firm_admin reassignment is audited. | Older linked verified check vs newer rejected one â†’ 409; notary reassign 403 / firm admin 200 + audit |
| 3 (D76) | **Remote bookings.**<br>â€¢ `remote_demo` needs `jurisdiction_settings.remote_notarization_allowed` (default: not allowed); otherwise 409 on staff, portal and public endpoints.<br>â€¢ Seed: Benadir allows it, Horizon doesn't. | All three endpoints refused, then allowed after enabling |
| 4 (D77) | **Sensitive matters.**<br>â€¢ The matter and its parties, conflict checks, tasks, comments, deadlines, approvals and messages are visible only to the responsible lawyer, the team and firm admin (`matters/access.py`).<br>â€¢ The creating staff member joins the team. | Outsider sees nothing (and 404); responsible lawyer, admin and new team member see everything; the client still sees its own messages |

| Gate | Result |
|------|--------|
| Backend tests | **59 passed** |
| Lint | ruff clean |
| Frontend | typecheck 0 errors, build OK |
| E2E 02 / 03 / 05 (Story A, Story B, isolation) | **3 passed** (2.7 min) |
| Demo data | reseeded on the real DB by the E2E teardown |

---

# Progress report Ã¢â‚¬â€ quality pass (2026-12-05, before 16:00 EAT)

**Status:** steps 1Ã¢â‚¬â€œ6 are done and committed (not pushed). All runs used your real PostgreSQL on port 7000.

| Gate | Result |
|------|--------|
| Backend tests | **53 passed** (pytest, real PostgreSQL) |
| Backend coverage | **89 %** (pytest-cov) |
| E2E (Playwright, Chromium) | **10 passed (6.2 min)** (incl. reload/rotation spec and axe accessibility spec) |
| Lint | ruff check + ruff format: clean Ã‚Â· ESLint (`--max-warnings=0`): clean |
| Frontend | typecheck 0 errors Ã‚Â· build OK |
| OpenAPI | 0 errors, 0 warnings (was 35 warnings) |
| Bundle | main JS **1,031.64 kB Ã¢â€ â€™ 376.30 kB** (gzip 294.23 Ã¢â€ â€™ 119.85 kB) |

## Steps
1. **Refresh-token rotation re-enabled (D69, supersedes D64).**
   - **Cause:** the old problem was "refresh on every reload".
   - **Fix:** the SPA keeps the access token across reloads (sessionStorage with an `exp` check). Refresh is single-flight, persists the new token first, and on a 401 retries once with the latest stored token.
   - **Config:** `JWT_ROTATE_REFRESH=True` by default.
   - **Tests:** backend `test_rotated_refresh_token_cannot_be_reused`; E2E `08-session-reload` (rapid reloads plus a forced rotation).
2. **N+1 removed (D70).**
   - **Fix:** ordered prefetches and in-Python selection; annotated comment counts (with explicit ordering, since GROUP BY drops Meta.ordering); portal joins.
   - **Tests:** 6 query-budget tests.
   - **Indexes:** `appointment(tenant, notary, start_at)`, `deadline(tenant, status, due_at)`, `journal(tenant, sequence_number)`.
3. **OpenAPI cleaned (D71).** Enum overrides, typed method fields, tags, and summaries on the PDF Ã‚Â§6 endpoints. `docs/openapi.yaml` and `docs/postman_collection.json` were regenerated.
4. **Lint (D72).**
   - **Backend:** ruff with `backend/pyproject.toml`; auto-fixes and formatting only, plus renaming the `I` alias in billing and removing one unused variable.
   - **Frontend:** ESLint flat config; a helper renamed to the custom hook `useMatterAction`, and `evidenceIds` memoised.
   - **CI:** both linters run in CI.
5. **Frontend robustness (D73).**
   - **Code splitting:** 29 lazy routes.
   - **Errors:** a global branded error boundary with retry.
   - **Accessibility:** axe on 6 screens with 0 serious/critical violations, after contrast fixes on buttons and grey/red text.
6. **Coverage:** pytest-cov reports 89%, now in the README.

## Senior review
See **docs/REVIEW_NEXT_STEPS.md**. It covers:
- **Real issues:** a login-throttle bypass behind Nginx (`NUM_PROXIES` not set), a spoofable audit IP, identity-check precedence, act reassignment, sensitive-matter restriction applying to documents only, and an expensive public slots endpoint.
- **Score estimate:** about 80Ã¢â‚¬â€œ84/100.
- **Ranked next steps:** led by deploying and recording the demo video.

## Not done
- Live VPS deployment and the demo video (owner).
- The issues listed in the review were **reported, not fixed**, as instructed.

---

# Earlier: improvements (2026-12-05, afternoon)

**Status:** all four steps are done and committed (not pushed).
- **Backend:** 46/46 tests pass (41 existing + 5 email).
- **E2E:** 8/8 Playwright tests pass.
- **Frontend:** typecheck clean (0 errors); production build OK.

## Ã¢Å¡Â  Your PostgreSQL disappeared during this session
- **What happened:**
  - Around 12:15 EAT a reseed failed with `AdminShutdown: terminating connection due to administrator command`.
  - Since then the **Windows service `postgresql-x64-18` no longer exists** and nothing listens on port 7000. The binaries and `C:/Program Files/PostgreSQL/18/data` are still there.
  - I did **not** touch, re-register or start your server.
- **What I ran instead:** the backend tests and E2E runs after that point used the private test cluster (127.0.0.1:7001) through `ENV_FILE`. E2E also ran on ports 8010/5180, because your own `runserver` and `npm run dev` were on 8000/5173.
- **What to do:** restore or reinstall the service (or re-run `backend\scripts\setup_db.ps1` on a working server), then run `pytest` and `npm run test:e2e`.

## Step 1 Ã¢â‚¬â€ UI polish
- **Logo:** the OmniTeckno logo file was ~60% transparent padding, so it is now trimmed to the artwork (proportions unchanged). It renders larger in the sidebar (h-14), on the login page (h-20/24) and in the public header (h-10/12), using the dark-background variant.
- **Mobile/tablet:**
  - Buttons are at least 36Ã¢â‚¬â€œ40px tall on phones.
  - Card values wrap instead of overflowing.
  - The calendar uses 2/4/7 columns depending on width.
  - Dialogs fit small screens, and the main area never scrolls sideways.
- **Verified automatically:** E2E spec 07 visits 15 screens across 4 roles at **390px and 768px** and asserts there is no horizontal overflow. It also checks the mobile drawer.

## Step 2 Ã¢â‚¬â€ Live updates (D65)
- **Polling:** focus refetch is on, and there's a 20 s poll for appointments, the calendar, the notary and lawyer workbenches, ID checks, acts, the journal, matters, tasks, approvals, deadlines, documents, invoices, the dashboard, notifications (unread count) and portal data. Polling pauses while the tab is hidden.
- **After actions:** every successful action invalidates all API queries.
- **Indicator:** an *Updated just now / x s ago* badge on the notary and lawyer workbenches, calendar, dashboard and portal.

## Step 3 Ã¢â‚¬â€ Playwright E2E (frontend/e2e, `npm run test:e2e`)
| Spec | Result |
|------|--------|
| 01 login per role Ã¢â€ â€™ correct home (admin, notary1, lawyer1, assistant, client.d, platform admin) | Ã¢Å“â€¦ |
| 02 Story A: blocked alert lists both missing items Ã¢â€ â€™ verify ID Ã¢â€ â€™ upload original Ã¢â€ â€™ complete Ã¢â€ â€™ NJ reference + DEMO badge | Ã¢Å“â€¦ |
| 03 Story B: close blocked Ã¢â€ â€™ lawyer2 approves review + approval Ã¢â€ â€™ lawyer1 closes MAT-2026-0005 | Ã¢Å“â€¦ |
| 04 assistant confirms a client booking Ã¢â€ â€™ client portal shows *Confirmed* after reload | Ã¢Å“â€¦ |
| 05 Horizon admin sees no Benadir clients/matters; Benadir matter URL Ã¢â€ â€™ *Matter not found* | Ã¢Å“â€¦ |
| 06 client pays in TEST MODE Ã¢â€ â€™ receipt served through the signed URL is a real PDF | Ã¢Å“â€¦ |
| 07 no horizontal overflow at 390px and 768px (+ mobile drawer) | Ã¢Å“â€¦ Ãƒâ€”2 |

- **Setup:** global setup and teardown run `reset_demo --yes --reseed`.
- **Screenshots:** 13 images in `docs/screenshots/e2e/`, now shown in the README.
- **CI:** an `e2e` job was added to `.github/workflows/tests.yml`, **non-blocking** until it has run green on GitHub.
- **Bugs the E2E found and fixed:**
  - A reload during an in-flight token refresh logged users out. Refresh rotation is now configurable and off by default (D64).
  - The matter and client detail pages showed an endless spinner on 404. They now show a *not found* page.

## Step 4 Ã¢â‚¬â€ Email (D67)
- **Configuration:** `EMAIL_BACKEND/HOST/PORT/HOST_USER/HOST_PASSWORD/USE_TLS/USE_SSL/DEFAULT_FROM_EMAIL` are read from `.env` and documented in `.env.example` and `.env.production.example` (Gmail app-password example, no credentials). Console stays the default.
- **Templates:** branded HTML + plain text (`core/emails.py`) for invitation, password reset, appointment confirmed/rescheduled/cancelled/declined/returned, and appointment and deadline reminders. Reminders still also go through the demo SMS adapter.
- **Failures:** logged, and never block a workflow.
- **Command and tests:** `manage.py send_test_email <address>`. There are 5 new tests (invitation, password reset, appointment confirmation, reminder, command), using the locmem backend.

## Not finished / limitations
- **Live VPS deployment:** not online. The config and guide are in `deploy/` and `docs/DEPLOYMENT.md`.
- **Demo video:** not recorded.
- **CI `e2e` job:** not yet observed on GitHub, so it is non-blocking.
- **Real SMTP:** not exercised. There are no credentials; only the console and locmem backends were tested.

---

# Earlier: final day (frontend)

Date: 2026-12-05 Ã‚Â· Status: **every PDF Ã‚Â§4 screen is built and loads real data. Backend 41/41 tests pass. Frontend typecheck and build pass with zero errors.**

## Step 0 Ã¢â‚¬â€ setup
- **Deploy SSH key:** `~/.ssh/omninotary_deploy` (ed25519, no passphrase). Public key:
  `ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAINDKOv3RSrfQAMU0smGzLWq8CCSnyef7FbRN8UF/CDlz omninotary-deploy`
- **GitHub:** the repository is published at https://github.com/captain-malik10/omninotary (branch `main`). History is verified clean: `docs/assignment.pdf` and `.env` are in no commit.
- **Swagger:** drf-spectacular-sidecar is set to `SIDECAR`, so Swagger assets are self-hosted (verified: `/api/docs/` loads `/static/drf_spectacular_sidecar/Ã¢â‚¬Â¦`).
- **Database:** the owner's PostgreSQL 18 (port 7000, configured in `backend/.env`) is set up, migrated and seeded with the demo data. The full suite on it returns **41 passed**.

## Step 1 Ã¢â‚¬â€ branding (docs/BRANDING.md)
- **Logos:** the official OmniTeckno logo and mark (omniteckno.com) and the OmniOS icon (omnios.us), in `frontend/src/assets/brand/`.
- **Colours:** taken from omniteckno.com `main.css` and cross-checked with Pillow: `#00AEFF`, `#00BFFF`, `#38BDF8`, `#0047B8`, navy `#060B14`, `#0B1322` and `#1A2844`, plus success, warning and error.
- **Fonts:** Inter and Poppins, self-hosted with @fontsource.

## Step 2 Ã¢â‚¬â€ frontend foundation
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

## Step 3 Ã¢â‚¬â€ screens (all commits are local)
| Priority | Screens |
|----------|---------|
| P1 Notary workbench | Today/pending/upcoming appointments with confirm (notary + fee), reschedule, reject, return-for-evidence and cancel (reasons required). ID-check queue with signed evidence preview and Verify / Reject (reason) / Simulate (DEMO). Acts: create from an appointment, attach or upload evidence, start, **Complete** (blocked alert, or success with the NJ reference and DEMO e-signature badge), correction. Read-only journal with linked corrections and snapshots. Document review. |
| P2 Lawyer workbench | Matter list with deadline and overdue strips. Matter detail tabs: overview with workflow actions (conflict check, assign lawyer, open, submit review, close with the blocked alert, archive), parties, conflict check run/resolve, tasks (priority, due date, comments, transitions, review approve/send back), deadlines, documents (folders, upload, versions, new version, preview/download), approvals, messages including internal notes, invoices. "My reviews & approvals" page. |
| P3 Firm admin dashboard | Stat cards plus recharts (appointments by status, revenue paid/refunded/net with a TEST MODE badge, notarial volume, workload per staff member), alerts, date filters and CSV export. Notaries and assistants get operational metrics without revenue. |
| P4 Client portal | Overview with status timeline and next steps; bookings via free slots, with cancel; identity upload and history; matters; documents with requested uploads and signed downloads; invoices with **Pay (TEST MODE)** and receipt download; messages; notifications. |
| P5 Public | `/` home, `/f/:slug` service directory with the appointment request form (slots, consent, up to 5 files), and a success page. |
| P6 | Week calendar per notary, coloured by status, with transitions and new appointment. Client intake (individual/business, consents) with list, search and detail. Template editor (fields, render, submit review, approve, export PDF). Staff invoices (lines from services with discount and tax, issue, pay test mode, refund, void). Reports and audit log (filters, CSV). Settings (profile, users and invitations, offices, services and pricing, availability, jurisdiction JSON). Platform tenants. Notifications page. |

## Step 4 Ã¢â‚¬â€ quality gates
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
- **Portal payment:** the client pays a partially paid invoice in test mode and receives receipt `RCT-Ã¢â‚¬Â¦`.
- Afterwards, the demo data was reset and reseeded so the stories are ready to show again.

## Not done / honest limitations
- **Live deployment:** not done, as instructed. The files and guide are ready.
- **Screenshots and the 5Ã¢â‚¬â€œ10 minute recording:** not done.
- **Frontend tests:** there are no automated browser (E2E) tests. The UI was verified by strict typecheck, a production build and endpoint checks per role, not by clicking through a browser.
- **Minimal P6 screens:** no drag-and-drop calendar, no rich-text template editor, and previews open the signed URL in a new tab.

## Run it
```powershell
# terminal 1 Ã¢â‚¬â€ backend (PostgreSQL on port 7000, configured in backend/.env)
cd backend; .\.venv\Scripts\python.exe manage.py runserver
# terminal 2 Ã¢â‚¬â€ frontend
cd frontend; npm install; npm run dev     # http://localhost:5173  (all demo passwords: Demo@12345)
```
