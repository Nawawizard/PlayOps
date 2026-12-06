#!/usr/bin/env bash
# MANUAL restore of a backup into the database in $PLAYOPS_ENV_FILE. Destructive: requires typing the
# target database name. Never run from CI. Stop the API first (docker compose -p playops stop api).
# Usage: restore.sh /opt/playops/backups/playops-....dump
set -euo pipefail
file="${1:?backup file required}"
ENV_FILE="${PLAYOPS_ENV_FILE:-/opt/playops/.env}"
PG_IMAGE="${PLAYOPS_PG_IMAGE:-postgres:16-alpine}"
[ -f "$file" ] || { echo "No such file: $file" >&2; exit 1; }
if [ -f "$file.sha256" ]; then sha256sum -c "$file.sha256"; fi
url=$(grep -E '^PLAYOPS_DATABASE_URL=' "$ENV_FILE" | head -1 | cut -d= -f2- | sed 's#postgresql+psycopg://#postgresql://#')
db=$(basename "${url%%\?*}")
read -r -p "This REPLACES all data in database '$db'. Type the database name to continue: " answer
[ "$answer" = "$db" ] || { echo "Aborted."; exit 1; }
"$(dirname "$0")/backup.sh" --if-initialized "pre-restore"   # safety copy of what is about to be replaced
docker run --rm --network host -e PGURL="$url" -v "$(dirname "$file"):/backup" "$PG_IMAGE" \
  sh -c 'pg_restore --clean --if-exists --no-owner --single-transaction --dbname="$PGURL" "/backup/'"$(basename "$file")"'"'
echo "Restore complete. Start the API and run: scripts/smoke_test.py --base <url>"
