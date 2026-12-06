#!/usr/bin/env bash
# Logical backup of the PlayOps database, verified before it is accepted.
# Usage: backup.sh [--if-initialized] [label]   (reads PLAYOPS_DATABASE_URL from $PLAYOPS_ENV_FILE)
#   --if-initialized  succeed without a backup when the database has no PlayOps schema yet
#                     (first deploy / restore into a fresh database)
set -euo pipefail
if_initialized=0
if [ "${1:-}" = "--if-initialized" ]; then if_initialized=1; shift; fi
ENV_FILE="${PLAYOPS_ENV_FILE:-/opt/playops/.env}"
BACKUP_DIR="${PLAYOPS_BACKUP_DIR:-/opt/playops/backups}"
KEEP_DAYS="${PLAYOPS_BACKUP_KEEP_DAYS:-30}"
PG_IMAGE="${PLAYOPS_PG_IMAGE:-postgres:16-alpine}"
label="${1:-manual}"

url=$(grep -E '^PLAYOPS_DATABASE_URL=' "$ENV_FILE" | head -1 | cut -d= -f2- | sed 's#postgresql+psycopg://#postgresql://#')
[ -n "$url" ] || { echo "PLAYOPS_DATABASE_URL missing in $ENV_FILE" >&2; exit 1; }

if [ "$if_initialized" = 1 ]; then
  has_schema=$(docker run --rm --network host -e PGURL="$url" "$PG_IMAGE" \
    sh -c 'psql "$PGURL" -tAc "select to_regclass('"'"'public.alembic_version'"'"') is not null"')
  if [ "$has_schema" != "t" ]; then
    echo "Database has no PlayOps schema yet; nothing to back up."
    exit 0
  fi
fi

mkdir -p "$BACKUP_DIR"
file="$BACKUP_DIR/playops-$(date -u +%Y%m%dT%H%M%SZ)-${label}.dump"
echo "Creating backup $(basename "$file")"
# The URL is passed through the environment, never on the command line or in logs.
docker run --rm --network host -e PGURL="$url" -v "$BACKUP_DIR:/backup" "$PG_IMAGE" \
  sh -c 'pg_dump --format=custom --no-owner --dbname="$PGURL" --file="/backup/'"$(basename "$file")"'"'
# Verify the archive is readable and contains the core tables.
docker run --rm -v "$BACKUP_DIR:/backup" "$PG_IMAGE" pg_restore --list "/backup/$(basename "$file")" > "$file.toc"
for t in users audit_logs stock_movements alembic_version; do
  grep -q "TABLE DATA public $t " "$file.toc" || { echo "Backup verification failed: table $t missing" >&2; exit 1; }
done
sha256sum "$file" > "$file.sha256"
find "$BACKUP_DIR" -name 'playops-*.dump*' -mtime +"$KEEP_DAYS" -delete
echo "Backup OK: $file ($(du -h "$file" | cut -f1))"
