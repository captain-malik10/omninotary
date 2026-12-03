#!/usr/bin/env bash
# Timestamped PostgreSQL (custom format) + media backup, 14-day retention.
# Usage (root): /srv/omninotary/deploy/scripts/backup.sh     — cron: deploy/cron/omninotary-backup
set -euo pipefail

DB_NAME="${DB_NAME:-omninotary}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/omninotary}"
MEDIA_DIR="${MEDIA_DIR:-/srv/omninotary/media}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
STAMP="$(date +%Y%m%d-%H%M%S)"

install -d -m 0700 "$BACKUP_DIR"
umask 077

DB_FILE="$BACKUP_DIR/${DB_NAME}-${STAMP}.dump"
echo "[$(date -Is)] dumping database $DB_NAME → $DB_FILE"
sudo -u postgres pg_dump --format=custom --no-owner --dbname="$DB_NAME" > "$DB_FILE"
pg_restore --list "$DB_FILE" > /dev/null   # sanity check: archive is readable

if [[ -d "$MEDIA_DIR" ]]; then
  MEDIA_FILE="$BACKUP_DIR/media-${STAMP}.tar.gz"
  echo "[$(date -Is)] archiving media → $MEDIA_FILE"
  tar -C "$(dirname "$MEDIA_DIR")" -czf "$MEDIA_FILE" "$(basename "$MEDIA_DIR")"
fi

echo "[$(date -Is)] removing backups older than ${RETENTION_DAYS} days"
find "$BACKUP_DIR" -maxdepth 1 -type f \( -name "${DB_NAME}-*.dump" -o -name "media-*.tar.gz" \) \
     -mtime +"$RETENTION_DAYS" -print -delete

echo "[$(date -Is)] backup complete"
ls -lh "$BACKUP_DIR" | tail -n 5
