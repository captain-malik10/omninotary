# Progress report — Part 3 (demo data, API docs, deployment, CI, documentation)

Date: 2026-12-03 · Status: **Steps 0–6 complete. 41/41 tests pass.** Stopped as instructed (no frontend yet).

## Step 0 — verification ⚠
- `backend/.env` still has an **empty `DB_PASSWORD`**, so `scripts\setup_db.ps1` has not run against your PostgreSQL on port 7000 (or it wrote somewhere else).
  Connecting to port 7000 failed with `fe_sendauth: no password supplied`.
- **Fallback, as instructed:** the private PostgreSQL 18 test cluster (127.0.0.1:7001, session scratchpad).
  - `migrate` applied the new `notary 0004` migration.
  - **38 passed** before any changes; **41 passed** at the end (`41 passed in 11.20s`).
- To use your own server, run `powershell -ExecutionPolicy Bypass -File scripts\setup_db.ps1` in `backend/`. Then run `migrate`, `pytest` and `seed_demo`.

## Commits (Part 3)
| Hash | Message |
|------|---------|
| d79c49f | fix(reports): revenue visible only to platform admin, firm admin and lawyer |
| d51cc79 | feat(demo): seed_demo and reset_demo with video stories A and B |
| bd128a6 | docs(api): OpenAPI export and Postman v2.1 collection |
| e64035f | deploy: Nginx, Gunicorn, systemd, reminders timer, backups and provisioning script |
| 75d29f2 | ci: GitHub Actions running pytest against a PostgreSQL 16 service with btree_gist |
| bf6d0ec | docs: README, database ERD and integrity notes |
| (this)  | docs: part 3 report, requirements status |

## Step 1 — revenue visibility (D53)
- `/api/reports/overview` and `/api/reports/export` include `revenue` only for **platform_admin, firm_admin and lawyer**.
- Notary and assistant get the same operational metrics with `revenue_visible: false` and no revenue rows in the CSV.
- Test: `test_revenue_visible_only_to_admin_and_lawyer`.

## Step 2 — demo data (D54–D56)
`manage.py seed_demo` (about 10 s) and `manage.py reset_demo --yes [--reseed]`. Every demo account's password is `Demo@12345`.

| Tenant | Content |
|--------|---------|
| Benadir Notary & Law Chambers (`benadir`) | Users: 1 firm admin, 2 notaries, 2 lawyers, 1 assistant, 4 portal clients. Mogadishu office with a Sat–Thu working week. 6 services in USD (4 from the PDF catalog, 1 configurable local "Land title transfer attestation", 1 consultation). 19 clients with consents; identity checks verified, pending, rejected (with reasons) and expired. 63 appointments (−30 to +14 days, every status). 26 completed acts with journal entries **NJ-2026-000001…026**, demo e-signature and seal records, and correction **000027**. 7 matters (archived, closed, open with an overdue deadline and task, Story B1, Story B2, intake, resolved conflict). Versioned PDFs (v1/v2). Messages, including internal notes. 11 invoices (paid, partially paid, unpaid and overdue, refunded, draft) with test-mode payments and receipt PDFs. Document requests, templates, notifications and audit events. |
| Horizon Legal Partners (`horizon`) | Users: admin, notary, lawyer, 1 client. Data: 1 matter, a confidential document, 1 invoice, 1 appointment. Used to prove isolation (verified through the API: Horizon sees 1 client and 1 matter). |
| Platform | `platform.admin@example.com` |

- **Story A** (verified through the API): `POST /complete` returns 409 with `[identity_not_verified, missing_required_documents]`. After verifying the ID and uploading the original document, completion produces NJ-2026-000028.
- **Story B:**
  - **MAT-2026-0004** is in `conflict_check` with a clear check and a lawyer assigned, ready to open.
  - **MAT-2026-0005** is `in_review`; closing is blocked by one task in review and one pending approval, both assigned to lawyer2.
- **reset_demo safety (D54):**
  - Migration `notary 0004` lets the journal trigger accept a DELETE **only** inside one transaction that sets `SET LOCAL omninotary.demo_reset='on'`.
  - It is gated by `ALLOW_DEMO_RESET=True` and `--yes`, and touches only the demo tenants and the demo platform admin.
  - UPDATE and TRUNCATE stay blocked. A normal DELETE is still refused, even for the postgres superuser (verified with psql and covered by tests).
- `docs/DEMO_ACCOUNTS.md`: an accounts table plus step-by-step UI click paths and equivalent API calls for Story A and Story B.

## Step 3 — API documentation
- `docs/openapi.yaml`: drf-spectacular, 0 errors.
- `docs/postman_collection.json`: Postman v2.1, 35 requests.
  - Has a `{{baseUrl}}` variable, collection-level Bearer auth (`{{accessToken}}`), and a Login test script that stores the access and refresh tokens.
  - Covers every PDF §6 path plus workflow extras.
  - Generator: `backend/scripts/make_postman.py`.

## Step 4 — deployment (Ubuntu 24.04, Nginx + Gunicorn + PostgreSQL, DuckDNS, certbot)
- **`deploy/nginx/omninotary.conf`:**
  - Serves the SPA from `frontend/dist` with the `try_files … /index.html` fallback and long-cached `/assets/`.
  - Proxies `/api/` and `/admin/` to the Gunicorn socket and serves `/static/`. `/media/` returns 404, so media is never served directly.
  - `client_max_body_size 12M`, gzip, and security headers (CSP, HSTS, X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy).
- **App server:**
  - `deploy/gunicorn/gunicorn.conf.py`: unix socket, gthread workers, umask 007.
  - `deploy/systemd/omninotary.service`: runs as the unprivileged `omninotary` user, `Restart=on-failure`, `EnvironmentFile=backend/.env`, with hardening.
  - `omninotary-reminders.service/.timer`: runs `send_reminders` every hour.
- **Backups:**
  - `deploy/scripts/backup.sh`: `pg_dump -Fc` plus a media tarball, timestamped, keeps 14 days.
  - `restore.sh`: asks for confirmation and takes a safety dump first.
  - `deploy/cron/omninotary-backup`: nightly at 02:30.
- **Provisioning:**
  - `deploy/scripts/setup_server.sh` is idempotent and does everything in order: packages, Node 20, app user, clone/pull, PostgreSQL role, database and btree_gist (also in template1), `.env` with generated secrets, venv, migrate, collectstatic, `check --deploy`, seed_demo, frontend build (or a placeholder page), Nginx, systemd, cron, UFW, certbot.
  - All scripts pass `bash -n`, are executable in git, and `.gitattributes` forces LF line endings.
- `backend/.env.production.example`: `DEBUG=False`, the domain in ALLOWED_HOSTS, CORS and CSRF, SSL redirect, HSTS, private media root.
- `docs/DEPLOYMENT.md`: VPS, DuckDNS, provisioning, HTTPS, updates, demo reset, backup and restore, operations, troubleshooting, security checklist.

## Step 5 — CI
`.github/workflows/tests.yml` runs on every push and pull request:
1. Starts a PostgreSQL 16 service and enables `btree_gist` in the database and `template1`.
2. Runs `check` and `makemigrations --check`.
3. Runs `migrate` and checks that the constraint and trigger exist.
4. Runs pytest (JUnit artifact) and OpenAPI validation.

The workflow has not run yet because there is no GitHub remote.

## Step 6 — documentation
- `docs/DATABASE.md`: Mermaid `erDiagram` of all models, plus notes on tenancy, the exclusion constraint, the journal trigger (including the reset exception) and other integrity rules.
- `README.md`: title, Mermaid architecture diagram, tech stack, features mapped to the brief, security and tenant isolation, local run, demo accounts, tests, API docs, deployment, **Limitations & mock integrations**, and a Screenshots placeholder.
- `CLAUDE.md` and `docs/REQUIREMENTS.md` are updated: SEC-10/11/12, INT-2 and SUB-2/3/4/6 are done; SUB-7 has its files done but no running server yet; SUB-5 and S-1…S-6 wait for the frontend.

## Tests
```
41 passed in 11.20s   (tests/test_auth.py 7 · test_demo.py 2 · test_scenarios.py 10 · test_security.py 22)
```

## Incomplete / needs you
1. **Your PostgreSQL on port 7000 is still not set up.** Run `scripts\setup_db.ps1` with the real postgres password, then `migrate`, `pytest` and `seed_demo`.
2. **React frontend** (PDF §4 screens) is not built yet. Until then, Nginx serves a placeholder page.
3. **Live deployment:** create the VPS and DuckDNS domain, then run `setup_server.sh` (docs/DEPLOYMENT.md). The files have not been run on a real Ubuntu host from here.
4. **GitHub:** create a repository, `git remote add origin …`, and push. The workflow then runs automatically.
5. Screenshots and the 5–10 minute demo recording, after the frontend exists (stories in docs/DEMO_ACCOUNTS.md).
