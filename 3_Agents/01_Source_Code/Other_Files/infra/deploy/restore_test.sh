#!/usr/bin/env bash
# Takrar Mitra - prove the latest backup can be restored (plan: "backup + restore test").
# Restores into a THROWAWAY Postgres container (production is never touched), counts rows, reports the time.
set -euo pipefail
APP_DIR="${APP_DIR:-/opt/takrar}"
OUT_DIR="${BACKUP_DIR:-/opt/takrar-backups}"
KEY="${BACKUP_KEY:-$APP_DIR/.backup_key}"
FILE="${1:-$(ls -1t "$OUT_DIR"/takrar-*.dump.gpg | head -1)}"
NAME="takrar-restore-test-$$"
START=$(date +%s)
docker run -d --rm --name "$NAME" -e POSTGRES_PASSWORD=restore -e POSTGRES_DB=takrar pgvector/pgvector:1.0.0-pg16 >/dev/null
trap 'docker stop "$NAME" >/dev/null 2>&1 || true' EXIT
for _ in $(seq 1 30); do docker exec "$NAME" pg_isready -U postgres -d takrar >/dev/null 2>&1 && break; sleep 1; done
sleep 2
gpg --batch --quiet --decrypt --passphrase-file "$KEY" "$FILE" \
  | docker exec -i "$NAME" pg_restore -U postgres -d takrar --no-owner --no-privileges --exit-on-error
q() { docker exec "$NAME" psql -U postgres -d takrar -tAc "$1"; }
echo "restored $(basename "$FILE") in $(( $(date +%s) - START )) s"
echo "  grievances       : $(q 'SELECT count(*) FROM grievances')"
echo "  history cases    : $(q 'SELECT count(*) FROM grievance_history')"
echo "  audit rows       : $(q 'SELECT count(*) FROM audit_log')"
echo "  audit checkpoints: $(q 'SELECT count(*) FROM audit_checkpoints')"
echo "  embeddings       : $(q 'SELECT count(*) FROM grievance_history WHERE embedding IS NOT NULL')"
echo "RESTORE TEST PASSED"
