#!/usr/bin/env bash
# Run ON THE SERVER by the deploy workflow (or by an operator).
# Usage: deploy.sh <image-tag>
# Order: pull images -> verified DB backup -> migrations (one-off container) -> roll out -> health check.
# Migrations are forward-only here; a failed rollout restores the previous images, and a schema
# rollback is a manual, reviewed step (docs/DEPLOYMENT.md).
set -euo pipefail
TAG="${1:?image tag required}"
ROOT="${PLAYOPS_ROOT:-/opt/playops}"
REGISTRY="${PLAYOPS_REGISTRY:?PLAYOPS_REGISTRY (e.g. ghcr.io/owner/playops) required}"
export PLAYOPS_ENV_FILE="${PLAYOPS_ENV_FILE:-$ROOT/.env}"
cd "$ROOT"
[ -f "$PLAYOPS_ENV_FILE" ] || { echo "Missing $PLAYOPS_ENV_FILE (create it on the server; see docs/DEPLOYMENT.md)" >&2; exit 1; }

export API_IMAGE="$REGISTRY/playops-api:$TAG" WEB_IMAGE="$REGISTRY/playops-web:$TAG"
compose() { docker compose -p playops -f "$ROOT/docker-compose.prod.yml" "$@"; }

prev_tag=$(cat "$ROOT/CURRENT_TAG" 2>/dev/null || true)
echo "Deploying $TAG (previous: ${prev_tag:-none})"
compose pull

"$ROOT/scripts/backup.sh" --if-initialized "pre-$TAG"

echo "Pending migrations:"
compose run --rm --no-deps api alembic current
compose run --rm --no-deps api alembic upgrade head
compose run --rm --no-deps api python -m app.cli bootstrap

rollout_ok=1
compose up -d --remove-orphans || rollout_ok=0
for _ in $(seq 1 30); do
  [ "$rollout_ok" = 1 ] || break
  if [ "$rollout_ok" = 1 ] && curl -fs "http://127.0.0.1:${WEB_PORT:-8080}/api/health" >/dev/null; then
    echo "$TAG" > "$ROOT/CURRENT_TAG"
    echo "Deployed $TAG — local health check OK"
    exit 0
  fi
  sleep 4
done

echo "Health check failed after rollout" >&2
compose logs --tail 100 api >&2 || true
if [ -n "$prev_tag" ]; then
  echo "Restoring previous images ($prev_tag); database schema left at new revision — review before retrying." >&2
  export API_IMAGE="$REGISTRY/playops-api:$prev_tag" WEB_IMAGE="$REGISTRY/playops-web:$prev_tag"
  compose up -d --remove-orphans || true
fi
exit 1
