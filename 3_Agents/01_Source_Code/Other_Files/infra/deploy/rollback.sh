#!/usr/bin/env bash
# One-command rollback (plan section 10, rule 7): redeploy a known-good git tag or commit.
#   bash infra/deploy/rollback.sh <user>@<server-ip> <site-address> <tag-or-commit>
# It reuses deploy.sh, so the same backup (pg_dump), checks and restore test run as for any deploy.
# Database changes are additive only, so an older version still runs on the newer database.
set -euo pipefail
if [ $# -ne 3 ]; then
  echo "usage: $0 <user>@<server-ip> <site-address> <tag-or-commit>" >&2; exit 2
fi
git rev-parse --verify --quiet "$3^{commit}" >/dev/null || { echo "unknown tag/commit: $3" >&2; exit 2; }
REF="$3" exec bash "$(dirname "$0")/deploy.sh" "$1" "$2"
