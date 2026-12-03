#!/usr/bin/env bash
# Idempotent provisioning for OmniNotary on a fresh Ubuntu 24.04 VPS (run as root; safe to re-run for updates).
#
#   export DOMAIN=omninotary.duckdns.org EMAIL=you@example.com REPO_URL=https://github.com/<you>/omninotary.git
#   sudo -E bash deploy/scripts/setup_server.sh
#
# Optional: BRANCH=main  SEED_DEMO=1 (default 1)  CERTBOT=1 (default 1)  APP_DIR=/srv/omninotary
set -euo pipefail

DOMAIN="${DOMAIN:?set DOMAIN, e.g. omninotary.duckdns.org}"
EMAIL="${EMAIL:?set EMAIL for Lets Encrypt expiry notices}"
REPO_URL="${REPO_URL:?set REPO_URL (git clone URL)}"
BRANCH="${BRANCH:-main}"
APP_USER="omninotary"
APP_DIR="${APP_DIR:-/srv/omninotary}"
DB_NAME="omninotary"
DB_USER="omninotary"
SEED_DEMO="${SEED_DEMO:-1}"
CERTBOT="${CERTBOT:-1}"

log() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
as_app() { sudo -u "$APP_USER" -H bash -c "$*"; }
[[ $EUID -eq 0 ]] || { echo "Run as root (sudo -E)."; exit 1; }
export DEBIAN_FRONTEND=noninteractive

log "1/12 System packages"
apt-get update -y
apt-get install -y --no-install-recommends python3 python3-venv python3-dev build-essential libpq-dev \
  postgresql postgresql-contrib nginx git curl ca-certificates ufw certbot python3-certbot-nginx cron

log "2/12 Node.js 20 (frontend build)"
if ! command -v node >/dev/null || [[ "$(node -v | sed 's/v\([0-9]*\).*/\1/')" -lt 20 ]]; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
  apt-get install -y nodejs
fi

log "3/12 Application user"
id -u "$APP_USER" >/dev/null 2>&1 || adduser --system --group --home "$APP_DIR" --shell /bin/bash "$APP_USER"
usermod -aG "$APP_USER" www-data
install -d -o "$APP_USER" -g "$APP_USER" -m 0755 "$APP_DIR"

log "4/12 Source code ($REPO_URL @ $BRANCH)"
if [[ -d "$APP_DIR/.git" ]]; then
  as_app "cd '$APP_DIR' && git fetch --prune origin && git checkout '$BRANCH' && git reset --hard 'origin/$BRANCH'"
else
  as_app "git clone --branch '$BRANCH' '$REPO_URL' '$APP_DIR.tmp' && cp -a '$APP_DIR.tmp/.' '$APP_DIR/' && rm -rf '$APP_DIR.tmp'"
fi
install -d -o "$APP_USER" -g www-data -m 0750 "$APP_DIR/media"
chmod +x "$APP_DIR"/deploy/scripts/*.sh

log "5/12 PostgreSQL role, database, btree_gist"
ENV_FILE="$APP_DIR/backend/.env"
if [[ -f "$ENV_FILE" ]]; then
  DB_PASSWORD="$(grep -E '^DB_PASSWORD=' "$ENV_FILE" | cut -d= -f2-)"
else
  DB_PASSWORD="$(openssl rand -hex 24)"
fi
if sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DB_USER'" | grep -q 1; then
  sudo -u postgres psql -v ON_ERROR_STOP=1 -c "ALTER ROLE $DB_USER WITH LOGIN CREATEDB PASSWORD '$DB_PASSWORD';"
else
  sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE ROLE $DB_USER WITH LOGIN CREATEDB PASSWORD '$DB_PASSWORD';"
fi
sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | grep -q 1 \
  || sudo -u postgres createdb --owner="$DB_USER" "$DB_NAME"
sudo -u postgres psql -v ON_ERROR_STOP=1 -d "$DB_NAME" -c "CREATE EXTENSION IF NOT EXISTS btree_gist;"
sudo -u postgres psql -v ON_ERROR_STOP=1 -d template1 -c "CREATE EXTENSION IF NOT EXISTS btree_gist;"

log "6/12 Environment file"
if [[ ! -f "$ENV_FILE" ]]; then
  cp "$APP_DIR/backend/.env.production.example" "$ENV_FILE"
  SECRET="$(openssl rand -base64 64 | tr -d '\n/+=' | cut -c1-64)"
  sed -i -e "s|^SECRET_KEY=.*|SECRET_KEY=$SECRET|" -e "s|^DB_PASSWORD=.*|DB_PASSWORD=$DB_PASSWORD|" \
         -e "s|omninotary.duckdns.org|$DOMAIN|g" -e "s|^MEDIA_ROOT=.*|MEDIA_ROOT=$APP_DIR/media|" "$ENV_FILE"
fi
chown "$APP_USER":"$APP_USER" "$ENV_FILE"
chmod 0600 "$ENV_FILE"

log "7/12 Python virtualenv, migrations, static files"
as_app "cd '$APP_DIR/backend' && { [[ -d .venv ]] || python3 -m venv .venv; } \
  && .venv/bin/pip install --quiet --upgrade pip && .venv/bin/pip install --quiet -r requirements.txt"
DJ="cd '$APP_DIR/backend' && set -a && . ./.env && set +a && .venv/bin/python manage.py"
as_app "$DJ migrate --noinput"
as_app "$DJ collectstatic --noinput --clear" >/dev/null
as_app "$DJ check --deploy" || true

if [[ "$SEED_DEMO" == "1" ]]; then
  log "8/12 Demo data"
  if as_app "$DJ shell -c \"from accounts.models import Tenant; import sys; sys.exit(0 if Tenant.objects.filter(slug='benadir').exists() else 1)\""; then
    echo "Demo data already present (use: manage.py reset_demo --yes --reseed)."
  else
    as_app "$DJ seed_demo"
  fi
else
  log "8/12 Demo data skipped (SEED_DEMO=0)"
fi

log "9/12 Frontend build"
if [[ -f "$APP_DIR/frontend/package.json" ]]; then
  as_app "cd '$APP_DIR/frontend' && npm ci --no-audit --no-fund && npm run build"
else
  install -d -o "$APP_USER" -g "$APP_USER" "$APP_DIR/frontend/dist"
  [[ -f "$APP_DIR/frontend/dist/index.html" ]] || cat > "$APP_DIR/frontend/dist/index.html" <<'HTML'
<!doctype html><html lang="en"><meta charset="utf-8"><title>OmniNotary</title>
<body style="font-family:system-ui;margin:3rem"><h1>OmniNotary &amp; Legal Services</h1>
<p>API is running: <a href="/api/docs/">/api/docs/</a>. The React frontend has not been built yet.</p></body></html>
HTML
  chown -R "$APP_USER":"$APP_USER" "$APP_DIR/frontend/dist"
fi

log "10/12 Nginx"
sed "s/__DOMAIN__/$DOMAIN/g" "$APP_DIR/deploy/nginx/omninotary.conf" > /etc/nginx/sites-available/omninotary
# keep certbot's TLS edits on re-runs: only replace if no certificate configured yet
if [[ -f /etc/letsencrypt/live/$DOMAIN/fullchain.pem ]] && [[ "$CERTBOT" == "1" ]]; then
  NEED_CERTBOT_REINSTALL=1
fi
ln -sf /etc/nginx/sites-available/omninotary /etc/nginx/sites-enabled/omninotary
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl enable --now nginx
systemctl reload nginx

log "11/12 systemd services, reminders timer, backups cron"
install -m 0644 "$APP_DIR"/deploy/systemd/omninotary.service /etc/systemd/system/
install -m 0644 "$APP_DIR"/deploy/systemd/omninotary-reminders.service /etc/systemd/system/
install -m 0644 "$APP_DIR"/deploy/systemd/omninotary-reminders.timer /etc/systemd/system/
install -m 0644 "$APP_DIR"/deploy/cron/omninotary-backup /etc/cron.d/omninotary-backup
systemctl daemon-reload
systemctl enable omninotary.service omninotary-reminders.timer
systemctl restart omninotary.service
systemctl start omninotary-reminders.timer

log "12/12 Firewall and HTTPS"
ufw allow OpenSSH >/dev/null
ufw allow 'Nginx Full' >/dev/null
ufw --force enable
if [[ "$CERTBOT" == "1" ]]; then
  if [[ "${NEED_CERTBOT_REINSTALL:-0}" == "1" ]]; then
    certbot install --nginx --cert-name "$DOMAIN" --redirect --non-interactive || true
  else
    certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m "$EMAIL" --redirect \
      || echo "certbot failed — check that $DOMAIN points to this server, then re-run with CERTBOT=1."
  fi
  systemctl reload nginx
fi

sleep 2
systemctl --no-pager --lines=5 status omninotary.service || true
echo
curl -fsS -o /dev/null -w "Public services directory → HTTP %{http_code}\n" "http://127.0.0.1/api/public/benadir/services" \
  -H "Host: $DOMAIN" || true
log "Done. Open https://$DOMAIN/api/docs/ — demo password: Demo@12345 (see docs/DEMO_ACCOUNTS.md)"
