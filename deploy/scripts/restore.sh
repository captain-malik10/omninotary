#!/usr/bin/env bash
# Restore a backup made by backup.sh.
# Usage (root): restore.sh /var/backups/omninotary/omninotary-YYYYmmdd-HHMMSS.dump [/var/backups/omninotary/media-YYYYmmdd-HHMMSS.tar.gz]
#
# The database is dropped and recreated from the dump (pg_restore runs as the postgres superuser, so btree_gist,
# the exclusion constraint and the journal triggers are recreated exactly). Rows are re-inserted, which the
# append-only journal trigger allows (it only blocks UPDATE/DELETE/TRUNCATE).
set -euo pipefail

DUMP="${1:?path to .dump file required}"
MEDIA_ARCHIVE="${2:-}"
DB_NAME="${DB_NAME:-omninotary}"
DB_USER="${DB_USER:-omninotary}"
MEDIA_DIR="${MEDIA_DIR:-/srv/omninotary/media}"

[[ -f "$DUMP" ]] || { echo "No such file: $DUMP"; exit 1; }
pg_restore --list "$DUMP" > /dev/null

read -r -p "This REPLACES database '$DB_NAME' (and media if given). Type the database name to continue: " ok
[[ "$ok" == "$DB_NAME" ]] || { echo "Aborted."; exit 1; }

echo "Stopping application…"
systemctl stop omninotary.service omninotary-reminders.timer || true

echo "Safety copy of the current database…"
SAFETY="/var/backups/omninotary/pre-restore-$(date +%Y%m%d-%H%M%S).dump"
install -d -m 0700 /var/backups/omninotary
sudo -u postgres pg_dump --format=custom --no-owner --dbname="$DB_NAME" > "$SAFETY" || true

echo "Recreating database…"
sudo -u postgres psql -v ON_ERROR_STOP=1 -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$DB_NAME' AND pid <> pg_backend_pid();" > /dev/null
sudo -u postgres dropdb --if-exists "$DB_NAME"
sudo -u postgres createdb --owner="$DB_USER" "$DB_NAME"
sudo -u postgres psql -v ON_ERROR_STOP=1 -d "$DB_NAME" -c "CREATE EXTENSION IF NOT EXISTS btree_gist;"
sudo -u postgres pg_restore --no-owner --role="$DB_USER" --dbname="$DB_NAME" --exit-on-error "$DUMP"
sudo -u postgres psql -d "$DB_NAME" -c "GRANT ALL ON ALL TABLES IN SCHEMA public TO $DB_USER; GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO $DB_USER;" > /dev/null

if [[ -n "$MEDIA_ARCHIVE" ]]; then
  echo "Restoring media…"
  [[ -d "$MEDIA_DIR" ]] && mv "$MEDIA_DIR" "${MEDIA_DIR}.before-restore.$(date +%s)"
  tar -C "$(dirname "$MEDIA_DIR")" -xzf "$MEDIA_ARCHIVE"
  chown -R omninotary:www-data "$MEDIA_DIR"
fi

echo "Starting application…"
systemctl start omninotary.service omninotary-reminders.timer
sudo -u omninotary bash -c 'cd /srv/omninotary/backend && set -a && . ./.env && set +a && .venv/bin/python manage.py migrate --check' \
  && echo "Restore complete (safety copy: $SAFETY)."
