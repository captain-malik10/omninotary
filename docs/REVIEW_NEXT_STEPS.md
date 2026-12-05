# Senior review & next steps — OmniNotary & Legal Services (Project 17)

Reviewed 2026-12-05 against `docs/assignment.pdf` (§1–§12), the code, tests and docs at commit `HEAD` on `main`.
I aim to be specific rather than flattering. Line numbers refer to the current files.

> **Update 2026-12-05, after this review.** Four issues are now **fixed**, each with tests (59 backend tests in total):
> - ✅ login-throttle bypass and spoofable audit IP (D74);
> - ✅ identity-check precedence and act reassignment (D75);
> - ✅ `remote_notarization_allowed` enforced (D76);
> - ✅ sensitive-matter scope extended to tasks, comments, deadlines, parties, approvals and messages (D77).
>
> They are marked **[FIXED]** below. Everything else is still open.

---

## A. Backend (Django 5.2 / DRF / PostgreSQL)

### A1. Architecture & organisation
**Strengths**
- **App layout:** apps follow the domain (`clients`, `scheduling`, `notary`, `matters`, `documents`, `billing`, `comms`, `reports`, `portal`, `public`), and each has a `services.py` that holds the workflow logic. Views are thin.
- **Shared building blocks:**
  - `core.mixins.TenantScopedViewSetMixin` scopes every queryset to the user's tenant, with per-action permissions.
  - `core.serializers.TenantModelSerializer` filters every writable FK to the user's tenant.
  - `core.exceptions.WorkflowError` gives one 409 shape with `details.missing`.
- **Auditing:** `audit.services.log_event` is called on every state change, and the audit log is append-only.

**Weaknesses**
- **Mixed responsibilities:** some views still hold orchestration, e.g. `documents/views.py::handle_upload` (~60 lines, client/staff branching) and the `portal/views.py` viewsets.
- **Duplication:** the portal re-implements staff endpoints (documents, invoices, messages) instead of reusing them with `client_lookup`, so rules exist twice and can drift.
- **Inline imports:** `from comms.services import notify` and similar appear inside functions (`matters/views.py`, `documents/services.py`) to avoid import cycles. That signals tight coupling between apps.
- **Loose service API:** a few services take untyped dicts (`billing.services._build_lines(raw: dict)`). Typed dataclasses would be clearer.

### A2. Data model & migrations
**Strengths**
- **Coverage:** every §5 entity exists, plus the supporting ones (Invitation, Availability, JournalSequence, ReferenceSequence, TaskComment, DocumentRequest), all tenant-owned with timestamps.
- **Real DB guarantees:**
  - a `btree_gist` exclusion constraint against double booking (`scheduling/models.py`);
  - a journal append-only trigger (`notary/migrations/0003`, `0004`);
  - check constraints (correction ⇔ supersedes, a demo e-signature is never `legally_compliant`, an approval needs a subject, end > start);
  - per-tenant unique references.
- **Indexes:** composite indexes for the hot filters, including the new `(tenant, notary, start_at)`, `(tenant, status, due_at)` and `(tenant, sequence_number)`.

**Gaps**
- **No soft delete or retention:** nothing models §3 "retention … must be configurable" beyond a `journal_retention_years` key in `Tenant.jurisdiction_settings`, which nothing enforces.
- **Weak tenant integrity in the DB:** tenant consistency between parent and child (e.g. an `InvoiceLine.tenant` equal to its `Invoice.tenant`) is only enforced in the application. There are no composite FKs or DB checks.
- **`Role` is a lookup table only:** there is no per-tenant custom role or permission matrix. "Firm admin: manage … permissions" (§2) is therefore only partly met; admins can change a user's role but not what a role may do.
- **No Hearing model:** "hearings" (§2 lawyer) are represented as `Deadline.kind="hearing"`. That works, but it is thin: no court or location fields.

### A3. Business rules vs §3: can anything be bypassed?
| Rule | Enforcement | Weak spot |
|------|-------------|-----------|
| No completed act without verified ID, authorised notary, required evidence **[(a)+(b) FIXED — D75]** | Server: `notary/services.py::completion_blockers` lists every missing item, inside a transaction with `select_for_update` | **(a)** `notary/services.py:48`: if the act has a linked `identity_check`, that check is used **instead of the client's latest one**. An older verified check can therefore pass while a newer one is rejected. **(b)** `notary/serializers.py:39` and `NotarialActViewSet.perform_update`: any notary of the firm can PATCH another notary's act and set `notary` to themselves, then complete it. That is still an authorised notary, but it is not the one assigned by staff. |
| Corrections create new versions | Journal: DB trigger + model guards. Documents: append-only `DocumentVersion` | OK. Templates bump `version`, but the old template body is **not** kept (only the current row), so template history is lost. |
| Request may be rejected / rescheduled / returned | Transition map in `scheduling/services.py` → 409 | OK |
| Legal flow intake → conflict → open → … → close | `matters/services.py` (open needs a clear/resolved check and a lawyer; close needs all tasks done and approvals approved) | Invoice/payment is **not** a precondition for closing (§3 lists invoice/payment before closure). Closure with unpaid invoices is allowed. |
| Only authorised staff access sensitive matter files **[FIXED — D77]** | `documents/services.py::visible_documents` / `can_access_document` | Only **documents** are restricted. Tasks, messages, deadlines and parties of a sensitive matter are visible to every staff member (`matters/views.py`, `comms/views.py` use plain `IsStaff`). |
| No legal-validity claim; jurisdiction configurable **[remote rule FIXED — D76]** | DEMO flags, watermark, `jurisdiction_settings` | `remote_notarization_allowed=false` in jurisdiction settings is **not enforced**: a `remote_demo` booking is still accepted (`scheduling/services.py::create_appointment` only checks `service.modes`). |

No rule is enforced only in the frontend. Every guard above is server-side; the UI only hides buttons.

### A4. Security vs §7
**Good:**
- tenant scoping on reads and writes (tested per resource);
- object-level 404 across tenants;
- JWT with rotation and blacklist (a replay test exists);
- upload extension + magic-byte + size checks;
- private media served via 5-minute signed tokens bound to a user, with permissions re-checked;
- structured errors;
- throttling;
- HSTS, CSP and secure cookies in production.

**Real issues found:**
1. **[FIXED — D74]** **Login rate limit can be bypassed behind Nginx (medium).**
   - **Cause:** `REST_FRAMEWORK` in `backend/config/settings.py` (line 131) does not set `NUM_PROXIES`. DRF's `get_ident()` therefore uses the **whole client-controlled `X-Forwarded-For` header** as the throttle key, and Nginx appends to whatever the client sent (`deploy/nginx/omninotary.conf:45`).
   - **Impact:** a brute-forcer can send a random `X-Forwarded-For` on each request and never hit `THROTTLE_LOGIN`.
   - **Fix:** set `"NUM_PROXIES": 1` and use `proxy_set_header X-Forwarded-For $remote_addr;`.
2. **[FIXED — D74]** **Spoofable IP in the audit log (low).** `audit/services.py:11` takes the **first** `X-Forwarded-For` entry, which the client controls. It should use the last proxy-added entry or `REMOTE_ADDR` behind a known proxy.
3. **Unauthenticated, expensive endpoint (low/medium, DoS).** `GET /api/public/{slug}/slots` calls `free_slots()` (`scheduling/services.py:291-305`), which runs **one SQL query per candidate slot per notary** (about 16 × notaries per call) under only the 60/min anonymous throttle. It should prefetch the day's appointments once.
4. **Signed download URLs end up in logs (low).** `/api/files/<token>` tokens appear in Nginx access logs and browser history. They expire in 5 minutes and are user-bound, so the risk is acceptable but worth mentioning.
5. **Tokens in web storage (accepted risk).** The refresh token is in `localStorage` and the access token in `sessionStorage`, so XSS could steal them. The strict CSP (`script-src 'self'`) mitigates this. HttpOnly-cookie refresh would be stronger.
6. **Reminders send email inside a DB transaction holding row locks** (`comms/services.py:107-160`). This is not a vulnerability, but slow SMTP keeps the `select_for_update` locks.

Validation is generally solid: serializers plus service checks, decimal limits, and future-date checks.

### A5. Performance
- **List endpoints:** N+1 was removed today and is guarded by 6 query-budget tests (`tests/test_performance.py`). Pagination is on every list (default 25, `?page_size` ≤ 500).
- **Heavy:** `public slots` (see above), `reports/services.py::_overview` (about 10 aggregate queries plus an annotated workload query, fine at demo scale), and `audit-events/export` (up to 50,000 rows built in memory, `audit/views.py:39`). It should stream with `StreamingHttpResponse`.
- **Frontend-induced load:** each screen requests up to 500 rows and polls every 20 s, and every action invalidates **all** queries (`frontend/src/lib/hooks.ts:51`). That is fine for the demo, but not for a firm with thousands of appointments.

### A6. Code quality
- **Tooling:** ruff lint and format are clean, ESLint is clean, and the OpenAPI schema has 0 warnings.
- **Coverage:** 89% backend. The lowest are `scheduling/views.py` (67%, `slots` and plain-edit branches), `portal/views.py` (75%), `documents/views.py` (76%) and `notary/services.py` (79%, the correction edge paths).
- **Long functions:** `scheduling/services.py::apply_transition` (~90 lines), `documents/views.py::handle_upload`, `core/demo_seed.py` (very long, but it is seed code).
- **Critical paths with thin tests:**
  - the template PDF export error paths;
  - invoice `void`;
  - `PATCH /api/appointments/{id}` plain edits;
  - the portal identity-check upload;
  - `reset_demo` FK edge cases;
  - concurrency (two simultaneous confirms are only tested at DB-constraint level, not via the API).

---

## B. Frontend (React 18 / TypeScript)

### B1. Structure & data fetching
- **Good:**
  - a small set of reusable pieces (`DataTable`, `StatusPill`, `Modal`/`Drawer`/`ConfirmDialog`, `BlockedActionAlert`, `FileUpload`, `useAction`/`useList`);
  - strict TypeScript;
  - route-level code splitting (main bundle 376 kB, was 1,032 kB);
  - a global error boundary.
- **Weak:**
  - API rows are typed as `Record<string, any>` (`lib/api.ts`), so the compiler does not catch field renames. Generating types from `docs/openapi.yaml` (e.g. `openapi-typescript`) would fix this.
  - Page files are large: `pages/lawyer/Lawyer.tsx` is about 500 lines with 12 components.
  - Forms mostly use local `useState`; only the auth forms use react-hook-form + zod.

### B2. PDF §4 screens
| Screen | Status | Gaps |
|--------|--------|------|
| Public directory + request form | Complete (free slots, consent, files) | No address map or office hours shown, and no confirmation email to anonymous requesters (only if they have a portal account) |
| Firm admin dashboard | Complete (stat cards, 4 charts, alerts, CSV) | No drill-down from a stat to the list |
| Notary workbench | Complete (requests, ID queue, acts, journal, document review) | Completing an act takes several clicks across tabs (see B3); document review is a flat list without a "needs review" state |
| Lawyer workbench | Complete (matter tabs, reviews/approvals) | No folder tree; folders are a text column |
| Client portal | Complete | Timeline labels are technical (`appointment.confirmed`) |
| Calendar, intake, template editor, reporting, settings | Present and working | Calendar is week-only, with no drag/drop and no day view; the template editor is a plain textarea; reports are limited to the dashboard plus the audit log |

Loading, empty and error states exist in `DataTable` and most cards. A few detail drawers show only a spinner, with no error state for transient 5xx errors.

### B3. UX
- **Story A:** about 9 clicks, switching between the *Acts* and *ID checks* tabs. A "Verify ID" button inside the act drawer would cut this in half.
- **Story B:** the lawyer2 flow is clear thanks to the *My reviews & approvals* page.
- **Labels:** status values come from enums (`returned_for_evidence` → "Returned for evidence"); fine. Some buttons are terse ("→ In review").
- **Responsiveness:** no overflow at 390px or 768px (E2E spec 07). Tables become cards on mobile, but action-heavy rows produce tall cards.
- **Accessibility:** axe finds 0 serious or critical violations on 6 screens (E2E spec 09). Charts are not described for screen readers.

### B4. Branding
- **Assets:** the official OmniTeckno logo and colours are taken from omniteckno.com (`docs/BRANDING.md`), with Inter and Poppins self-hosted.
- **Consistency:** navy chrome, brand-blue primary actions and the OmniTeckno logo on login, sidebar, public header and error page.
- **Contrast tweaks:** the success and danger button colours are darkened versions of the brand palette.
- **Emails:** HTML emails use a text wordmark, not the logo image, to avoid remote images.

### B5. Performance & robustness
- **Polling:** 20 s on about 14 resource groups, paused when the tab is hidden. Combined with invalidate-all after every action, the network is chatty.
- **Token refresh:** single-flight, rotation-safe, with an E2E test for reloads. One residual edge case: a reload exactly during an expiry-driven refresh can still log the user out.
- **Charts:** `recharts` is about 40% of the dashboard chunk.

---

## C. Scoring (honest estimate vs §11)
| Category (points) | Strong | Weak / missing | Estimate |
|---|---|---|---|
| **Business logic & workflow correctness (25)** | Every §3 flow is implemented server-side with transition maps. The completion guard lists every missing item. Matter open/close gates work. The journal is append-only at DB level. All 8 §9 scenarios are automated. | ~~Linked-check precedence~~, ~~act reassignment~~ and ~~remote rule~~ are fixed (D75/D76). Still open: closure does not require invoice/payment; template history is not versioned. | **22–23** (was 21–22) |
| **Mandatory feature completeness (25)** | All 16 page-2 features have UI + API + persistence + permissions. | Roles/permissions are not configurable per firm; hearings are only a deadline kind; reports are thin (no per-period revenue or volume breakdown); no real retention policy. | **21–22** |
| **React UX & usability (10)** | Consistent branded UI, responsive, accessible (axe), live updates, clear blocked-action alerts. | Multi-tab Story A; plain calendar and template editor; technical timeline labels. | **7–8** |
| **Django APIs & database design (15)** | Clean DRF design; exact §6 paths; OpenAPI with 0 warnings; DB constraints and triggers; indexes; N+1 guarded. | Portal duplicates staff endpoints; tenant consistency of children only enforced in the app; heavy public slots endpoint. | **13** |
| **Security & tenant isolation (10)** | Isolation tested on reads and writes; object-level 404; signed private files; upload sniffing; JWT rotation and blacklist; CSP and HSTS; proxy-aware throttling (D74); sensitive-matter scope (D77). | Tokens in web storage; signed URLs in logs. | **9** (was 8) |
| **Testing & documentation (10)** | 53 backend tests (89% coverage), 10 Playwright tests incl. axe, query budgets, CI, README, ERD, decisions log, deployment guide, Postman. | CI E2E job not yet proven green on GitHub; no frontend unit tests. | **9** |
| **Deployment demonstration (5)** | Complete Nginx/Gunicorn/systemd/backup/certbot scripts and guide. | **No live deployment and no demo recording** (§10 asks for "evidence of a running deployment" and a 5–10 min video). | **1–2** |
| **Total** | | | **≈ 82–86 / 100** (was 80–84; deployment and video are still the largest gaps) |

### Requirements that are missing, partial or weak (with where to fix)
| PDF item | State | Where |
|---|---|---|
| §10 Evidence of a running deployment | **Missing** | Run `deploy/scripts/setup_server.sh` on a VPS; add the URL and screenshots to the README |
| §10 Demo recording (5–10 min) | **Missing** | Follow `docs/DEMO_ACCOUNTS.md` Story A/B; link the video in the README |
| §2 Firm admin manages *permissions* | Partial (role assignment only) | `accounts/admin_views.py` UserViewSet; add a per-tenant role→capability map |
| §2 Lawyer manages *hearings* | Weak (Deadline kind) | `matters/models.py` Deadline; UI `pages/lawyer/Lawyer.tsx` Deadlines tab |
| §3 Invoice/payment before closure | Not enforced | `matters/services.py::close_matter` |
| §3 Retention configurable | Not implemented beyond a setting key | `accounts.Tenant.jurisdiction_settings`; add a purge/archival job |
| §3 Remote notarization jurisdiction-dependent | **FIXED (D76)** | `scheduling/services.py::create_appointment` |
| §3 Sensitive matter files | **FIXED (D77)**: documents and all matter children | `matters/views.py`, `comms/views.py` querysets |
| p2 Reports & exports | Basic (overview + CSV + audit) | `reports/services.py`; add per-period revenue, notarial volume by month, overdue lists with CSV |
| p2 Document preview | Opens a signed URL in a new tab | Add an inline PDF/image viewer modal in `components/domain.tsx` |
| §7 Rate limits | **FIXED (D74)** | `config/settings.py` (`NUM_PROXIES`), `deploy/nginx/omninotary.conf` |

---

## D. Next steps

### D1. Top 10 tasks by points per hour
| # | Task | Gain | Effort | How |
|---|------|------|--------|-----|
| 1 | **Deploy to the VPS + DuckDNS + HTTPS** | Deployment 5, plus credibility everywhere | 60–90 min | `sudo -E bash deploy/scripts/setup_server.sh` (docs/DEPLOYMENT.md), then screenshot the site and add the URL to the README |
| 2 | **Record the 5–10 min demo video** | §10 deliverable; supports UX and business-logic scores | 45 min | Script = `docs/DEMO_ACCOUNTS.md` Story A, Story B, isolation, test-mode payment, audit export |
| 3 | ✅ **DONE** — **Fix the throttle bypass** (`NUM_PROXIES=1`, Nginx `X-Forwarded-For $remote_addr`) and the audit IP | Security +1 | 15 min | `config/settings.py`, `deploy/nginx/omninotary.conf`, `audit/services.py::_client_ip`; add a test that a fake `X-Forwarded-For` does not reset the counter |
| 4 | ✅ **DONE** — **Close the identity-check precedence and act-reassignment holes** | Business logic +1 | 20 min | `notary/services.py:48`: require the linked check to also be the latest non-expired check; make `notary` read-only after creation in `notary/serializers.py`; add 2 tests |
| 5 | ✅ **DONE** — **Restrict tasks, messages and deadlines of sensitive matters** | Security +0.5, business +0.5 | 30 min | Reuse a `visible_matters(user)` filter in `matters/views.py` and `comms/views.py`; add a test |
| 6 | **"Verify ID" and "Upload original" buttons inside the act drawer** | UX +1 | 30 min | `pages/notary/NotaryWorkbench.tsx` ActDrawer: show the latest ID check with Verify/Reject buttons |
| 7 | **Require settled invoices (or an explicit waiver) before closing a matter** | Business +0.5 | 20 min | `matters/services.py::close_matter` adds an `unpaid_invoices` blocker; update the Story B seed and E2E |
| 8 | ✅ **DONE** — **Enforce `remote_notarization_allowed`** | Business +0.5 | 10 min | `scheduling/services.py::create_appointment`; add a test |
| 9 | **Richer reports**: revenue and notarial volume per month, overdue list, CSV for each | Features +1 | 45 min | `reports/services.py` + a Reports tab in `pages/staff/Reports.tsx` |
| 10 | **Generated API types for the SPA** (`openapi-typescript docs/openapi.yaml`) | Code quality, defence | 40 min | Replace `Row` in the main pages |

### D2. Live-demo risks and how to avoid them
- **Stale or used-up demo state.** Story A or B already completed means nothing is left to show. Run `manage.py reset_demo --yes --reseed` right before recording (the E2E suite also reseeds).
- **Story A appointment date.** It is "today at 11:00", or tomorrow on a Friday. If you demo late in the day, the calendar shows it in the past. That is harmless, but say so.
- **Throttling.** Repeated wrong logins hit HTTP 429 for a minute. Use the documented password `Demo@12345`.
- **Polling noise.** Toasts or list jumps every 20 s while you talk. Keep the browser tab focused and avoid editing forms during a refresh. This is a known UX rough edge.
- **PDF preview opens a new tab.** Pop-up blockers can stop it. Allow pop-ups for the demo domain.
- **Email links point to `FRONTEND_URL`.** Make sure it matches the deployed domain, otherwise reset and invite links break.
- **`DEBUG=False` with a wrong `ALLOWED_HOSTS` or CSRF origin returns 400 or 403** on the live site. Re-check `.env` after deployment (`check --deploy` runs in `setup_server.sh`).
- **Platform admin on the dashboard sees all tenants mixed together.** Pass `?tenant=` or explain it as the cross-tenant view.

### D3. The 10 hardest questions in the technical defence
1. **"How exactly do you guarantee tenant isolation? Could a forged ID leak data?"**
   - **Reads:** `core/mixins.py::TenantScopedViewSetMixin.get_queryset` filters by `request.user.tenant_id`, so other tenants' objects 404.
   - **Writes:** `core/serializers.py::TenantModelSerializer` restricts every FK queryset to the tenant, so foreign IDs fail validation.
   - **Object level:** `IsSameTenant` checks every object.
   - **Tests:** `tests/test_scenarios.py::test_scenario_5_*`, `tests/test_security.py::test_tenant_isolation_*`, and the E2E spec 05.
2. **"How do you prevent double booking under concurrency?"**
   - **Application check:** `scheduling/services.py::apply_transition` takes `select_for_update` on the appointment and runs `find_conflicts`.
   - **Database backstop:** the `appointment_no_notary_overlap` exclusion constraint (`btree_gist`, `tstzrange &&`, only for confirmed/rescheduled). An `IntegrityError` from it is translated into a 409 `double_booking`.
   - **Test:** `tests/test_security.py::test_double_booking_blocked_by_exclusion_constraint`.
3. **"What stops someone editing or deleting the notary journal, even with SQL access?"**
   - Model guards in `notary/models.py` (`save`/`delete`/QuerySet).
   - A PL/pgSQL trigger blocking UPDATE/DELETE/TRUNCATE (`notary/migrations/0003`, `0004`).
   - The only DELETE bypass is transaction-local and used by `reset_demo` (D54).
   - Corrections are new rows with `supersedes`.
   - A DB owner could drop the trigger, so in production the app role should not own the table.
4. **"Why does completion return 409 with a list instead of 400?"**
   - It is a state or business-rule conflict, not a malformed request.
   - `core/exceptions.py::WorkflowError` returns `details.missing` so the UI (`BlockedActionAlert`) can show every blocker at once (`notary/services.py::completion_blockers`).
5. **"How do signed downloads work and why not serve media from Nginx?"**
   - `documents/services.py::make_download_token` issues a `TimestampSigner` token bound to version, user and disposition, with a 300 s max age.
   - `SignedFileView` re-checks `can_access_document` when serving.
   - Nginx returns 404 for `/media/` (`deploy/nginx/omninotary.conf`).
   - **Trade-off:** Django streams the files; `X-Accel-Redirect` would be the scalable next step.
6. **"Your refresh-token rotation was disabled earlier. Why, and is it fixed?"**
   - **Cause (D64):** every page load refreshed, so a reload during that call lost the rotated token.
   - **Fix (D69):**
     - the access token lives in `sessionStorage` with an `exp` check, so a reload doesn't refresh;
     - refresh is single-flight and persists the new token first;
     - on a 401 it retries once with the latest stored token (`frontend/src/lib/api.ts`).
   - **Tests:** `tests/test_auth.py::test_rotated_refresh_token_cannot_be_reused` and E2E `08-session-reload`.
   - **Residual edge:** a reload during an expiry-driven refresh.
7. **"Is the login rate limit effective in production?"**
   - **Yes, since D74.** `core/net.py::client_ip` trusts `X-Forwarded-For` only from `TRUSTED_PROXIES`, and then only the last, proxy-written entry. Nginx overwrites the header with `$remote_addr`.
   - All throttles (`core/throttles.py`) and the audit log use it.
   - **Test:** `tests/test_auth.py::test_forged_x_forwarded_for_does_not_reset_login_throttle`.
8. **"How are uploads validated? Could I upload HTML/JS renamed as .pdf?"**
   - `documents/services.py::validate_upload` checks the extension allow-list, then **magic bytes** must match it (PDF/PNG/JPEG/DOCX zip with `word/document.xml`), then the 10 MB size limit.
   - Files are served with `X-Content-Type-Options: nosniff` and private caching.
   - **Test:** `tests/test_security.py::test_upload_type_and_size_limits` (spoofed PDF rejected).
9. **"What happens to performance with 50,000 appointments?"**
   - **Today:** server pagination (≤ 500), constant-query list endpoints (`tests/test_performance.py`) and composite indexes (`scheduling/migrations/0002_perf_indexes`).
   - **Weak spots:**
     - the SPA does client-side search over up to 500 rows, so it needs server-side search and pagination;
     - `free_slots` runs per-slot queries;
     - the audit CSV builds everything in memory, so it needs streaming.
10. **"How does the system avoid claiming legal validity, and how would you plug in a real e-signature or ID provider?"**
    - **Demo labelling:**
      - all integrations go through `core/adapters/*` (abstract base + Demo implementation);
      - records carry `is_demo` / `is_test_mode`;
      - `SignatureRecord.legally_compliant` defaults False, with a DB check for demo signatures;
      - PDFs are watermarked (`core/pdf.py`);
      - the UI shows DEMO badges and a global banner.
    - **A real provider:** implement the adapter interface, select it per tenant via `jurisdiction_settings`, and only then allow `legally_compliant=True` for that provider.
