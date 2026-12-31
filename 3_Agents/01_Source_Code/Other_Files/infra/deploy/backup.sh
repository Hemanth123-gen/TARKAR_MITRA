#!/usr/bin/env bash
# Takrar Mitra - encrypted database backup (run nightly by cron on the server; safe to run by hand).
#   bash infra/deploy/backup.sh            -> /opt/takrar-backups/takrar-<UTC time>.dump.gpg (keeps the last 7)
# Encryption: AES-256 (gpg symmetric) with the key file .backup_key (made on the team laptop, never in Git).
set -euo pipefail
APP_DIR="${APP_DIR:-/opt/takrar}"
OUT_DIR="${BACKUP_DIR:-/opt/takrar-backups}"
KEY="${BACKUP_KEY:-$APP_DIR/.backup_key}"
KEEP="${BACKUP_KEEP:-7}"
COMPOSE="docker compose -f $APP_DIR/infra/docker/docker-compose.yml --env-file $APP_DIR/.env"

[ -s "$KEY" ] || { echo "missing $KEY"; exit 1; }
mkdir -p "$OUT_DIR"; chmod 700 "$OUT_DIR"
STAMP=$(date -u +%Y%m%d-%H%M%S)
FILE="$OUT_DIR/takrar-$STAMP.dump.gpg"
# custom format (-Fc): compressed, restorable table by table
$COMPOSE exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  | gpg --batch --yes --quiet --symmetric --cipher-algo AES256 --passphrase-file "$KEY" -o "$FILE"
chmod 600 "$FILE"
SIZE=$(du -h "$FILE" | cut -f1)
ls -1t "$OUT_DIR"/takrar-*.dump.gpg | tail -n +$((KEEP + 1)) | xargs -r rm -f
echo "backup ok: $FILE ($SIZE); keeping the newest $KEEP"
