# Deployment guide — Ubuntu 24.04 · Nginx · Gunicorn · PostgreSQL · DuckDNS · Let's Encrypt

```
Browser ──HTTPS──▶ Nginx ──┬─ /             → frontend/dist (React build, SPA fallback)
                           ├─ /static/      → backend/staticfiles (admin, Swagger UI)
                           ├─ /api/, /admin/ → unix:/run/omninotary/gunicorn.sock → Django (Gunicorn)
                           └─ /media/       → 404 (files only via /api/files/<signed token>, 5 min)
Django ──▶ PostgreSQL 16 (localhost:5432, btree_gist, exclusion constraint, journal triggers)
systemd: omninotary.service (Gunicorn) · omninotary-reminders.timer (hourly) · cron: nightly backup
```

| File | Purpose |
|------|---------|
| `deploy/scripts/setup_server.sh` | Idempotent provisioning; re-run it to update the app |
| `deploy/nginx/omninotary.conf` | Nginx site: SPA, API proxy, static files, security headers, gzip, no media |
| `deploy/gunicorn/gunicorn.conf.py` | Gunicorn on a unix socket |
| `deploy/systemd/omninotary.service` | App service: non-root `omninotary` user, `Restart=on-failure`, loads `backend/.env` |
| `deploy/systemd/omninotary-reminders.{service,timer}` | Runs `manage.py send_reminders` every hour |
| `deploy/scripts/backup.sh`, `restore.sh`, `deploy/cron/omninotary-backup` | Backups (pg_dump + media, 14-day retention) and restore |
| `backend/.env.production.example` | Production settings template |

## 1. Create the VPS
1. Create an **Ubuntu 24.04 LTS** VPS on any provider (Hetzner, DigitalOcean, Contabo and similar all work). 1 vCPU and 2 GB RAM is enough for the demo.
2. Add your SSH key and note the **public IPv4**.
3. Log in and patch the system:
   ```bash
   ssh root@<IP>
   apt update && apt -y upgrade && reboot
   ```
4. Recommended: create a sudo user for yourself and disable password SSH logins.

## 2. Domain with DuckDNS
1. Go to https://www.duckdns.org, sign in, and create a subdomain such as `omninotary` (giving `omninotary.duckdns.org`).
2. Set **current ip** to the VPS IPv4 and click *update ip*.
3. Check that it resolves: `dig +short omninotary.duckdns.org` should print the VPS IP. Wait a minute if it doesn't.

DuckDNS IPs are static as long as you don't change them. A VPS IP normally never changes, so no update cron job is needed.

## 3. Provision (one command)
```bash
sudo apt -y install git
git clone https://github.com/<you>/omninotary.git /tmp/omninotary
export DOMAIN=omninotary.duckdns.org EMAIL=you@example.com REPO_URL=https://github.com/<you>/omninotary.git
sudo -E bash /tmp/omninotary/deploy/scripts/setup_server.sh
```
The script prints a heading for each of its 12 steps:
1. Installs packages.
2. Installs Node 20.
3. Creates the `omninotary` user.
4. Clones the code to `/srv/omninotary`.
5. Creates the PostgreSQL role and database with a random password, and enables `btree_gist` in the database and in `template1`.
6. Writes `backend/.env` (mode 600) from `.env.production.example` with a fresh `SECRET_KEY`.
7. Creates the venv, runs `migrate` and `collectstatic`, and runs `check --deploy`.
8. Runs `seed_demo`, unless you set `SEED_DEMO=0`.
9. Builds the frontend. Until a frontend exists, it serves a placeholder page.
10. Configures Nginx.
11. Installs the systemd service, the reminders timer and the backup cron job.
12. Enables the UFW firewall (OpenSSH and Nginx Full only) and runs **certbot**.

## 4. HTTPS with Let's Encrypt
The script runs `certbot --nginx -d $DOMAIN --redirect`. To run it manually instead:
```bash
sudo certbot --nginx -d omninotary.duckdns.org -m you@example.com --agree-tos --redirect
sudo systemctl reload nginx
sudo certbot renew --dry-run        # auto-renewal is installed by the certbot package (systemd timer)
```
Notes:
- With `DEBUG=False`, Django redirects HTTP to HTTPS and sets secure cookies and HSTS, so finish this step before testing in a browser.
- Check the result: https://omninotary.duckdns.org/api/docs/ should open Swagger, and `curl -I https://omninotary.duckdns.org` should show the security headers.

## 5. Updating the application
Re-run the same script. It pulls the branch, installs requirements, migrates, collects static files, rebuilds the frontend and restarts Gunicorn. It keeps `.env`, the database and the TLS certificate.
```bash
cd /srv/omninotary && sudo -E bash deploy/scripts/setup_server.sh
```
Quick update of backend code only:
```bash
sudo -u omninotary -H bash -c 'cd /srv/omninotary && git pull && cd backend && .venv/bin/pip install -r requirements.txt \
  && set -a && . ./.env && set +a && .venv/bin/python manage.py migrate && .venv/bin/python manage.py collectstatic --noinput'
sudo systemctl restart omninotary
```
To reset the demo before recording a video:
```bash
sudo -u omninotary -H bash -c 'cd /srv/omninotary/backend && set -a && . ./.env && set +a && .venv/bin/python manage.py reset_demo --yes --reseed'
```

## 6. Backups and restore
- **Automatic:** `/etc/cron.d/omninotary-backup` runs `backup.sh` nightly at 02:30. Each run creates a `pg_dump -Fc` file and `media-*.tar.gz` in `/var/backups/omninotary` (mode 700) and keeps 14 days.
- **Manual backup:** `sudo /srv/omninotary/deploy/scripts/backup.sh`
- **Restore:**
  ```bash
  sudo /srv/omninotary/deploy/scripts/restore.sh /var/backups/omninotary/omninotary-20261203-023000.dump \
       /var/backups/omninotary/media-20261203-023000.tar.gz
  ```
  It asks you to type the database name. It then takes a safety dump, recreates the database and runs pg_restore as postgres (which restores `btree_gist`, the constraint and the triggers), restores the media and restarts the app.
- **Off-site copies:** copy `/var/backups/omninotary` elsewhere regularly, for example `rsync` to another host or object storage.

## 7. Operations cheat-sheet
```bash
sudo systemctl status omninotary                 # app status
sudo journalctl -u omninotary -f                 # Gunicorn/Django logs
sudo systemctl list-timers | grep omninotary     # reminders timer
sudo journalctl -u omninotary-reminders          # reminder runs (DEMO SMS lines)
sudo tail -f /var/log/nginx/error.log
sudo -u omninotary -H bash -c 'cd /srv/omninotary/backend && set -a && . ./.env && set +a && .venv/bin/python manage.py createsuperuser'
```

## 8. Troubleshooting
| Symptom | Fix |
|---------|-----|
| **502 Bad Gateway** | `systemctl status omninotary`, then `journalctl -u omninotary -n 100`. Usually `.env` is wrong (DB password) or a migration is missing. Check the socket exists: `ls -l /run/omninotary/`. |
| Redirect loop or "too many redirects" | Make sure Nginx sends `X-Forwarded-Proto` (it does in our config) and that the HTTPS server block from certbot exists. |
| **400 Bad Request** | The domain is missing from `ALLOWED_HOSTS` in `backend/.env`. Restart after editing. |
| CSRF error in /admin | Set `CSRF_TRUSTED_ORIGINS=https://<domain>`. |
| Swagger or admin without CSS | Run `manage.py collectstatic`, and check that `/srv/omninotary` is mode 755 so nginx can read `backend/staticfiles`. |
| `type "gist_int8_ops"` / extension errors on migrate | Run `sudo -u postgres psql -d omninotary -c "CREATE EXTENSION btree_gist;"` and the same in `template1`. |
| certbot fails | DNS isn't pointing at the server yet (`dig +short <domain>`), or port 80 is blocked (`ufw status`). Re-run with `CERTBOT=1`. |
| Upload returns 413 | The file is over 12 MB (Nginx). Django's limit is 10 MB and returns a structured 400. |
| `reset_demo` refuses | `ALLOW_DEMO_RESET=True` must be in `.env`, and pass `--yes`. Never enable it for a real firm. |
| Journal delete or update fails | That is intended: the journal is append-only. Record a correction instead. |

## 9. Security checklist
- **Network:** only ports 22, 80 and 443 are open (UFW). PostgreSQL listens on localhost only (Ubuntu default).
- **Secrets:** the app runs as the unprivileged `omninotary` user, `.env` is mode 600, and secrets are never committed.
- **HTTPS:** HSTS and secure cookies are on, and the CSP, X-Frame-Options DENY and nosniff headers are set.
- **Files:** uploads are validated (type, magic bytes, size), media is never served by Nginx, and downloads use 5-minute signed links.
- **Abuse:** DRF throttling is on, with a strict login rate.
- **Recovery:** backups are nightly, with a tested restore procedure.

## Public demo via Cloudflare Tunnel (Windows PC, no VPS)
Use this when no VPS is available, e.g. because Render is unreachable. It serves the app from this Windows PC through a Cloudflare **quick tunnel**.

> ⚠ The link works **only while the PC and the script window are running**, and the `https://<random>.trycloudflare.com` URL **changes on every start**. It is for demos, not production.

**How it works (single origin, D78):**
```
Browser ──HTTPS──▶ Cloudflare edge ──tunnel──▶ cloudflared (this PC) ──HTTP──▶ waitress 127.0.0.1:8080 ─▶ Django
                                                                           ├─ /api, /admin           → Django
                                                                           ├─ /static                → WhiteNoise (collectstatic)
                                                                           ├─ /, /assets, deep links → frontend/dist (SPA fallback)
                                                                           └─ /media                 → 404 (files only via signed /api/files/…)
```
- Waitress trusts `X-Forwarded-Proto`/`X-Forwarded-For` only from cloudflared on 127.0.0.1. Django therefore sees HTTPS, so signed download URLs are absolute `https://` links and session cookies are secure, and it sees the real visitor IP for throttling and the audit log.
- Gunicorn does not run on Windows, which is why waitress is used.

**One-time settings in `backend/.env`** (never committed):
```
DEBUG=False
ALLOWED_HOSTS=localhost,127.0.0.1,.trycloudflare.com
CSRF_TRUSTED_ORIGINS=https://*.trycloudflare.com,http://localhost:8080,http://127.0.0.1:8080
SECURE_SSL_REDIRECT=False        # TLS ends at Cloudflare; the tunnel already forces HTTPS
SECURE_HSTS_SECONDS=0            # the hostname changes on every start
SPA_DIST=C:/Users/MALIK/Desktop/omninotary/frontend/dist
TRUSTED_PROXIES=127.0.0.1,::1
```

**Start:**
```powershell
cd C:\Users\MALIK\Desktop\omninotary
powershell -ExecutionPolicy Bypass -File scripts\start_public_demo.ps1            # builds the SPA first
powershell -ExecutionPolicy Bypass -File scripts\start_public_demo.ps1 -SkipBuild # reuse frontend/dist
powershell -ExecutionPolicy Bypass -File scripts\start_public_demo.ps1 -Reseed    # also reset the demo data
```
- **What the script does:**
  1. Checks PostgreSQL on port 7000.
  2. Builds the SPA, unless you pass `-SkipBuild`.
  3. Runs `migrate` and `collectstatic`.
  4. Starts waitress on `127.0.0.1:8080` and waits for it to be healthy.
  5. Runs `cloudflared tunnel --url http://localhost:8080` and prints **`PUBLIC_URL=https://….trycloudflare.com`**. The URL is also saved to `logs/public_url.txt`.
- **Stop:** press Ctrl+C or close the window; the backend is stopped too.
- **Logs:** `logs/backend.err.log` and `logs/tunnel.log`.
- **Demo accounts:** see `docs/DEMO_ACCOUNTS.md`. The password is `Demo@12345`.

**Notes:**
- Email links (invitations, password reset) use `FRONTEND_URL` from `.env`. Set it to the current tunnel URL if you demo those flows.
- To go back to local development, set `DEBUG=True` and remove `SPA_DIST` in `backend/.env`, then use `runserver` and `npm run dev`.

## Render + Supabase + Cloudflare (free, permanent)
The app runs without this PC, on free tiers only (DECISIONS D79).

**Live now:**

| What | URL |
|------|-----|
| App (Cloudflare Worker) | https://omninotary.codebymalik.workers.dev |
| Swagger | https://omninotary.codebymalik.workers.dev/api/docs/ |
| API origin (Render; browsers never call it directly) | https://omninotary-api-fsp5.onrender.com |
| Database | Supabase project in eu-central-1; Session pooler `aws-0-eu-central-1.pooler.supabase.com:5432` |

The Render service runs in **Oregon (us-west)**. It was created through the Render connector, which didn't use `region: frankfurt` from `render.yaml`. Warm API calls through the Worker take about 230 ms. To cut the cross-Atlantic database round trips, recreate the service in Frankfurt later; Render can't move an existing service.

```
Browser ──HTTPS──▶ Cloudflare Worker  omninotary.codebymalik.workers.dev   (frontend/wrangler.toml, frontend/worker/index.ts)
                    ├─ /, /assets, deep links → React build (Workers static assets, SPA fallback)
                    ├─ /media/*              → 404 (files only via signed /api/files/<token>)
                    └─ /api/*, /admin/*, /static/* ──HTTPS──▶ Render web service omninotary-api-fsp5.onrender.com  (render.yaml)
                                                              gunicorn → Django (API, admin, Swagger, WhiteNoise /static)
                                                                 └──TLS──▶ Supabase PostgreSQL (Session pooler, IPv4, role omninotary_app)
```
- **One origin, no CORS:** the browser only ever talks to the `workers.dev` URL. The Worker proxies the API server-side and sets `X-Forwarded-For` (visitor IP), `X-Forwarded-Proto` and `X-Forwarded-Host`.
- **Absolute URLs:** Django (`USE_X_FORWARDED_HOST=True`) builds signed download links and redirects on the `workers.dev` host. As a safety net, the Worker also rewrites any leftover `onrender.com` URL in `Location` headers and JSON bodies.
- **Files:** Render's free plan has no persistent disk, so document files are stored in PostgreSQL (`FILE_STORAGE=database`, table `core_storedfile`). They are still served only through 5-minute signed links.
- **Startup:** every start runs `migrate`, then `seed_demo --if-empty` (seeds only when the demo tenants don't exist; never wipes or duplicates), then gunicorn.

### a) Supabase (database)
1. Go to https://supabase.com, choose **New project**, and set:
   - **Name:** `omninotary`;
   - **Database password:** click *Generate a password* and store it in your password manager;
   - **Region:** **Central EU (Frankfurt)**, which is the same region as the Render service in `render.yaml`.
2. Wait until the project is ready.
3. Go to **Database → Extensions**, search `btree_gist` and switch it **on**. The default schema `extensions` is fine. The migration uses `CREATE EXTENSION IF NOT EXISTS` and skips it if it's already there.
4. **Dedicated application role (used by this project).** The app doesn't connect as `postgres`. It uses its own login role, **`omninotary_app`**, which owns the application tables in schema `public`. The `postgres` role has been granted `omninotary_app`, so an admin session can also manage those tables.
   - The default privileges for `anon`/`authenticated` on schema `public` were **revoked on purpose**, so the Supabase Data API exposes nothing. **Don't re-grant them.**
   - To set up such a role on a new project, use the SQL editor. Choose your own strong password and never commit it:
     ```sql
     CREATE ROLE omninotary_app LOGIN PASSWORD '<strong password>';
     GRANT USAGE, CREATE ON SCHEMA public TO omninotary_app;
     GRANT USAGE ON SCHEMA extensions TO omninotary_app;   -- btree_gist lives there
     GRANT omninotary_app TO postgres;
     ```
5. Click **Connect** (top bar), open the **Connection String** tab (type **URI**), and use the **Session pooler**.
   - For this project, the pooler host is **`aws-0-eu-central-1.pooler.supabase.com`, port 5432**.
   - Through the pooler, the user name is `<role>.<project-ref>`. The app's string therefore has this form:
     `postgresql://omninotary_app.<project-ref>:<password>@aws-0-eu-central-1.pooler.supabase.com:5432/postgres`

   Use the **Session pooler**, not:
   - **Direct connection**, which is IPv6-only and unreachable from Render;
   - the **Transaction pooler** (port 6543).
6. Insert the password without brackets. If it contains `@ : / ? # % &`, URL-encode those characters, or use letters and digits only.

   Keep this string secret. It goes only into the Render dashboard (`DATABASE_URL`), never into git, a file or a chat.

### b) Render (API)
1. Push the repository to GitHub; it must contain `render.yaml` at the root.
2. Go to https://dashboard.render.com and choose **New → Blueprint**.
3. Connect GitHub if asked, select the `omninotary` repository and click **Connect**.
4. **Blueprint Name:** `omninotary`. Render reads `render.yaml` and lists one web service, `omninotary-api` (Free, Frankfurt).
5. In the **DATABASE_URL** field, paste the Supabase Session pooler string from step a6. `SECRET_KEY` is generated by Render; everything else comes from `render.yaml`.
6. Click **Deploy Blueprint** (labelled **Apply** on some accounts). The first deploy installs the requirements and runs `collectstatic`, then on start runs `migrate` and seeds the demo data. This takes about 3–6 minutes.
7. Wait until the service shows **Live**. Note its URL; Render adds a suffix when the name is taken. **This project: `https://omninotary-api-fsp5.onrender.com`.** Use it in step c3.
8. Check `<service URL>/api/docs/`. Swagger should load. Some networks (e.g. this office connection) can't reach Render origins directly; then check through the Worker URL instead. The **Logs** tab shows `Demo ready…` on the first start and `Demo data already present; skipping seed` after later restarts.

**Resetting the demo data.** Render's **Shell** tab is available on paid instance types only. On the free plan, run the reset from this PC against Supabase. Files live in the database, so this is a complete reset:
```powershell
cd C:\Users\MALIK\Desktop\omninotary\backend
$env:DATABASE_URL = "<Session pooler string: omninotary_app.<ref> or your own postgres.<ref>>"   # this window only, never in a file
$env:FILE_STORAGE = "database"
$env:ALLOW_DEMO_RESET = "True"
.\.venv\Scripts\python.exe manage.py reset_demo --yes --reseed     # takes a few minutes over the internet
Remove-Item Env:DATABASE_URL, Env:FILE_STORAGE                      # back to the local database
```
On a paid instance, run `python manage.py reset_demo --yes --reseed` in the **Shell** tab instead.

### c) Cloudflare (frontend + proxy)
1. Sign in or sign up at https://dash.cloudflare.com. The free plan is enough.
2. Open PowerShell and log in:
   ```powershell
   cd C:\Users\MALIK\Desktop\omninotary\frontend
   npm install
   npx wrangler login        # opens the browser: click "Allow"
   ```
3. Check `API_ORIGIN` in `frontend/wrangler.toml` (no trailing slash). **This project: `https://omninotary-api-fsp5.onrender.com`.** Change it if Render gave the service a different URL, or pass `--var API_ORIGIN:https://<your-service>.onrender.com` to the deploy command. It isn't a secret.
4. Deploy:
   ```powershell
   npx wrangler deploy       # runs `npm run build` first, then uploads dist/ + the Worker
   ```
   On the first deploy, Wrangler may ask you to register a `workers.dev` subdomain for your account (any free name). It prints the URL, `https://omninotary.<your-subdomain>.workers.dev`. **This project: `https://omninotary.codebymalik.workers.dev`** (account subdomain `codebymalik`).
5. Open that URL and sign in with a demo account (`docs/DEMO_ACCOUNTS.md`, password `Demo@12345`).
6. Optional: in Render → `omninotary-api` → **Environment**, add `FRONTEND_URL=https://omninotary.codebymalik.workers.dev`, so links in (console) emails point at the app. Save; Render redeploys.

**Updating later:**
- **Backend:** push to GitHub; Render auto-deploys.
- **Frontend:** run `npx wrangler deploy` again from `frontend/`.

**Test locally:**
```powershell
npx wrangler dev --var API_ORIGIN:http://127.0.0.1:8000
```
This uses a local backend. Run waitress with `--no-clear-untrusted-proxy-headers` so the `X-Forwarded-*` headers reach Django, like gunicorn does on Render.

### d) Limits of the free tiers
- **Cold starts:** Render free services **sleep after 15 minutes without traffic**. The first request after that takes **about 1 minute** while the service wakes up; the Worker simply waits for it. The keep-awake schedule below prevents this for about 21 hours a day.
- **Supabase:** free projects are **paused after about a week of inactivity**. Restore them from the Supabase dashboard. The database limit is 500 MB, which is plenty for the demo. Document files count toward it; uploads are capped at 10 MB.
- **Keep-alive (GitHub Action):** `.github/workflows/keepalive.yml` runs **every day at 06:00 UTC** and can be started by hand (GitHub → **Actions** → **keepalive** → **Run workflow**).
  - **What it does:** it requests `https://omninotary.codebymalik.workers.dev/api/public/benadir` and retries for up to 3 minutes to allow for a cold start. The run fails (red ✗, and GitHub emails you) if the site never returns 200.
  - **Why:** the request goes through the Worker to Render, and the endpoint runs a database query. The Supabase project therefore gets daily activity and is never paused, and the daily ping also checks that the whole chain still works.
  - **Limits:**
    - On its own, one ping a day doesn't stop Render's 15-minute sleep; the keep-awake schedule below handles that.
    - GitHub disables scheduled workflows after **60 days without commits** in the repository. Re-enable it under Actions if that happens.

### e) Keep-awake schedule (Cloudflare Cron Trigger)
Reviewers are in the US, Kenya and Somalia, so the site should answer instantly at almost any hour (DECISIONS D82).

- **Cron:** `frontend/wrangler.toml` → `[triggers] crons = ["*/10 0-1,5-23 * * *"]`. Every 10 minutes, the Worker's `scheduled()` handler sends `GET <API_ORIGIN>/api/public/benadir` directly to Render, with a 60-second timeout and one retry. It logs the status and never throws. Render never reaches its 15-minute idle limit, and Supabase gets activity all day.
- **Quiet window:** **02:00–04:59 UTC**, which is 05:00–07:59 in Mogadishu/Nairobi and evening in the US. In that window Render may go to sleep, and the first visit afterwards takes about 1 minute.
- **Hours budget:** about 21 h/day ≈ **640–650 Render instance-hours a month**. Render free gives **750 h/month per workspace**, and that budget is **shared with the chatbot backend** in the same workspace. Running 24/7 (~744 h) would use up the whole allowance, and Render would suspend free services for the rest of the month. That is why this schedule is deliberately not 24/7. The chatbot backend has roughly 100 h/month left, so it must be allowed to sleep.
- **How to switch to 24/7:** only if the chatbot moves to another Render workspace or the plan is upgraded. Set `crons = ["*/10 * * * *"]` in `frontend/wrangler.toml`, then run `cd frontend; npx wrangler deploy`. To stop keep-awake, remove the `[triggers]` block and deploy again; the daily GitHub health check stays.
- **Check that it runs:** Cloudflare dashboard → **Workers & Pages** → `omninotary` → **Logs**, or run `npx wrangler tail omninotary`. Each run logs `keepalive */10 0-1,5-23 * * *: …/api/public/benadir -> 200`.
- **Test it locally:**
  ```powershell
  npx wrangler dev --test-scheduled --var API_ORIGIN:<origin>
  ```
  Then `POST http://127.0.0.1:8787/cdn-cgi/handler/scheduled?cron=*/10+*+*+*+*`. In this Wrangler version the classic `/__scheduled` path is served by the static-assets layer.
- **Monthly quotas:** Render free gives 750 instance hours per month, and Cloudflare Workers free gives 100,000 requests per day. Requests for static assets don't run the Worker.
- **Not production:** this is a demo setup. A real firm needs paid plans, object storage for files, database backups/PITR and its own domain. See the VPS guide above.

### Troubleshooting (Render / Supabase / Worker)
| Symptom | Fix |
|---------|-----|
| Render deploy fails at `migrate` with `Network is unreachable` / `could not translate host name` | You pasted the Direct connection (IPv6) string. Use the **Session pooler** URI. |
| `password authentication failed` | Wrong password in `DATABASE_URL`, or special characters not URL-encoded. |
| `type "gist_int8_ops" does not exist` / `btree_gist` errors | Enable `btree_gist` in Supabase → Database → Extensions, then on Render click **Manual Deploy → Deploy latest commit**. |
| Worker returns `backend_unreachable` (502) | Render is still starting or the deploy failed. Check Render's **Logs**, and check `API_ORIGIN` in `wrangler.toml`. |
| 400 Bad Request through the Worker | The host isn't allowed. `ALLOWED_HOSTS` must contain `.workers.dev` (it does in `render.yaml`). |
| Download link points at `onrender.com` | `USE_X_FORWARDED_HOST` must be `True` on Render. The Worker also rewrites such URLs. |
