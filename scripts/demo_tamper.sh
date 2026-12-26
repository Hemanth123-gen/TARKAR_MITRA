#!/usr/bin/env bash
# Trust & Scale Centre button 1, live: show that editing ONE audit row is detected, then put it back.
#   bash scripts/demo_tamper.sh [audit_row_id]        (laptop or server, from the repo / app folder)
# Only the database OWNER can do this (the API's own user cannot even try), so this is the
# "insider with database access" attack. The hash chain + Ed25519 checkpoints catch it.
set -euo pipefail
cd "$(dirname "$0")/.."
C="docker compose -f infra/docker/docker-compose.yml --env-file .env"
sql() { $C exec -T postgres sh -c "psql -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" -tAc \"$1\""; }
verify() { $C exec -T api python -c "
import asyncio
from app.database.connection import get_sessionmaker
from app.core import audit_chain
async def m():
    async with get_sessionmaker()() as db:
        r = await audit_chain.verify(db)
        print('  ->', 'All records untouched' if r.ok else f'Record #{r.first_bad_record} tampered: {r.problem}',
              f'({r.rows_checked} rows, {r.checkpoints_checked} signed checkpoints checked)')
asyncio.run(m())"; }

ID="${1:-$(sql "SELECT id FROM audit_log ORDER BY id DESC OFFSET 50 LIMIT 1")}"
ORIGINAL=$(sql "SELECT summary FROM audit_log WHERE id = $ID")
echo "1) Before:"; verify
echo "2) An insider edits audit row #$ID (summary was: \"${ORIGINAL:0:60}...\")"
sql "ALTER TABLE audit_log DISABLE TRIGGER USER; UPDATE audit_log SET summary = 'nothing happened here' WHERE id = $ID; ALTER TABLE audit_log ENABLE TRIGGER USER;" >/dev/null
echo "3) Verify again:"; verify
echo "4) Restoring the original text"
ESCAPED=${ORIGINAL//\'/\'\'}
sql "ALTER TABLE audit_log DISABLE TRIGGER USER; UPDATE audit_log SET summary = '$ESCAPED' WHERE id = $ID; ALTER TABLE audit_log ENABLE TRIGGER USER;" >/dev/null
echo "5) Verify after restore:"; verify
