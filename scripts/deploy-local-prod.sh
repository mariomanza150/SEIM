#!/usr/bin/env bash
# Rebuild and redeploy the seim-localprod Docker Compose stack (bash / WSL / self-hosted runner).
#
# Usage:
#   ./scripts/deploy-local-prod.sh
#   ./scripts/deploy-local-prod.sh --no-cache
#   ./scripts/deploy-local-prod.sh --skip-pull
#   ./scripts/deploy-local-prod.sh --skip-build
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

COMPOSE_FILE="docker-compose.local-prod.yml"
PROJECT_NAME="seim-localprod"
ENV_FILE=".env.local-prod"
HEALTH_URL="http://localhost:8020/health/live/"
HEALTH_TIMEOUT_SEC="${HEALTH_TIMEOUT_SEC:-180}"

NO_CACHE=0
SKIP_PULL=0
SKIP_BUILD=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --no-cache) NO_CACHE=1 ;;
        --skip-pull) SKIP_PULL=1 ;;
        --skip-build) SKIP_BUILD=1 ;;
        -h|--help)
            echo "Usage: $0 [--no-cache] [--skip-pull] [--skip-build]"
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            exit 1
            ;;
    esac
    shift
done

step() {
    echo ""
    echo "==> $1"
}

command -v docker >/dev/null 2>&1 || { echo "Docker CLI not found." >&2; exit 1; }

if [[ ! -f "$ENV_FILE" ]]; then
    echo "$ENV_FILE not found. Copy env.local-prod.example to .env.local-prod first." >&2
    exit 1
fi

if [[ "$SKIP_PULL" -eq 0 ]]; then
    step "Pulling latest git changes"
    git pull --ff-only
fi

if [[ "$SKIP_BUILD" -eq 0 ]]; then
    step "Building production images (web, celery, celery-beat)"
    BUILD_ARGS=(compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" build)
    if [[ "$NO_CACHE" -eq 1 ]]; then
        BUILD_ARGS+=(--no-cache)
    fi
    BUILD_ARGS+=(web celery celery-beat)
    docker "${BUILD_ARGS[@]}"
fi

step "Ensuring db and redis are up"
docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
    up -d --no-build --wait db redis

BACKUP_DIR="${SEIM_DB_BACKUP_DIR:-backups/local-prod}"
BACKUP_KEEP="${SEIM_DB_BACKUP_KEEP:-10}"
BACKUP_MIN_BYTES="${SEIM_DB_BACKUP_MIN_BYTES:-1024}"
mkdir -p "$BACKUP_DIR"
DB_PASSWORD="$(grep -E '^\s*DB_PASSWORD\s*=' "$ENV_FILE" | head -1 | cut -d= -f2- | tr -d "\"'" || true)"
DB_PASSWORD="${DB_PASSWORD:-changeme123}"
DUMP_STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DUMP_FILE="$BACKUP_DIR/seim_prod-${DUMP_STAMP}.dump"
TOC_FILE="$BACKUP_DIR/seim_prod-${DUMP_STAMP}.toc.txt"
step "Pre-migrate database backup (pg_dump -> $DUMP_FILE)"
docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
    exec -T -e "PGPASSWORD=$DB_PASSWORD" db \
    pg_dump -U seimuser -d seim_prod -Fc > "$DUMP_FILE"

DUMP_SIZE="$(wc -c < "$DUMP_FILE" | tr -d ' ')"
echo "pg_dump size: ${DUMP_SIZE} bytes (minimum ${BACKUP_MIN_BYTES})"
if [[ "${DUMP_SIZE}" -lt "${BACKUP_MIN_BYTES}" ]]; then
    echo "ERROR: pg_dump verification failed: dump size ${DUMP_SIZE} < ${BACKUP_MIN_BYTES}" >&2
    exit 1
fi
step "Verify dump (pg_restore --list)"
docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
    exec -T db pg_restore --list - < "$DUMP_FILE" > "$TOC_FILE"
if [[ ! -s "$TOC_FILE" ]]; then
    echo "ERROR: pg_restore --list produced empty TOC; migrate aborted" >&2
    exit 1
fi
# Retention: keep newest N dumps (+ TOC sidecars).
i=0
# shellcheck disable=SC2012
for old in $(ls -1t "$BACKUP_DIR"/seim_prod-*.dump 2>/dev/null); do
    i=$((i + 1))
    if [[ "$i" -gt "$BACKUP_KEEP" ]]; then
        stem="${old%.dump}"
        rm -f "$old" "${stem}.toc.txt" "${stem}.toc.err"
    fi
done

step "Applying migrations (one-shot migrate service)"
docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" \
    --profile migrate run --rm migrate

step "Starting / updating stack"
docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" --env-file "$ENV_FILE" up -d --remove-orphans

step "Waiting for health check ($HEALTH_URL)"
deadline=$((SECONDS + HEALTH_TIMEOUT_SEC))
healthy=0
while (( SECONDS < deadline )); do
    if curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
        healthy=1
        break
    fi
    sleep 5
done

if [[ "$healthy" -ne 1 ]]; then
    echo "Health check timed out after ${HEALTH_TIMEOUT_SEC}s." >&2
    docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" logs --tail 40 web || true
    exit 1
fi

step "Deploy complete"
echo "App: http://localhost:8020/seim/"
echo "Health: $HEALTH_URL"
docker compose -p "$PROJECT_NAME" -f "$COMPOSE_FILE" ps
