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
