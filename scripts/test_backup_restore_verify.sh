#!/usr/bin/env bash
# Non-destructive restore verification for encrypted (or plain) custom-format dumps.
#
# Verifies:
#   1. Ciphertext decrypts (when AGE_IDENTITY_FILE is set / file ends in .age)
#   2. pg_restore --list returns a TOC (schemas/tables present)
#   3. Optional: pg_restore into a temporary database, then DROP that database
#
# Never writes into the live application database. Never commits keys.
#
# Usage:
#   AGE_IDENTITY_FILE=/path/to/age-identity.txt \
#     ./scripts/test_backup_restore_verify.sh /path/to/seim_….dump.age
#
#   ./scripts/test_backup_restore_verify.sh /path/to/seim_….dump   # plain -Fc
#
# Optional:
#   VERIFY_TEMP_DB=1   — create/drop a throwaway DB and restore into it
#   POSTGRES_CONTAINER, POSTGRES_USER, POSTGRES_ADMIN_DB
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

load_env() {
  local f
  for f in "${REPO_ROOT}/.env.local-prod" "${REPO_ROOT}/.env.lean" "${REPO_ROOT}/.env.prod" "${REPO_ROOT}/.env"; do
    if [[ -f "${f}" ]]; then
      set -a
      # shellcheck disable=SC1090
      source "${f}"
      set +a
      return 0
    fi
  done
}
load_env

INPUT="${1:-}"
if [[ -z "${INPUT}" || ! -f "${INPUT}" ]]; then
  echo "Usage: $0 <dump.dump|dump.dump.age>" >&2
  exit 2
fi

POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-seim-db-local-prod}"
POSTGRES_USER="${POSTGRES_USER:-seimuser}"
POSTGRES_ADMIN_DB="${POSTGRES_ADMIN_DB:-postgres}"
VERIFY_TEMP_DB="${VERIFY_TEMP_DB:-0}"
AGE_IDENTITY_FILE="${AGE_IDENTITY_FILE:-}"

TMP_DIR="$(mktemp -d)"
cleanup() { rm -rf "${TMP_DIR}"; }
trap cleanup EXIT

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }

if ! docker ps --format '{{.Names}}' | grep -qx "${POSTGRES_CONTAINER}"; then
  echo "ERROR: Postgres container '${POSTGRES_CONTAINER}' is not running." >&2
  exit 1
fi

DUMP_FILE="${TMP_DIR}/verify.dump"
case "${INPUT}" in
  *.age)
    if [[ -z "${AGE_IDENTITY_FILE}" || ! -f "${AGE_IDENTITY_FILE}" ]]; then
      echo "ERROR: AGE_IDENTITY_FILE must point to a private age identity (never commit it)." >&2
      exit 1
    fi
    if ! command -v age >/dev/null 2>&1; then
      echo "ERROR: age is required to decrypt .age backups." >&2
      exit 1
    fi
    log "Decrypting ${INPUT}"
    age -d -i "${AGE_IDENTITY_FILE}" -o "${DUMP_FILE}" "${INPUT}"
    ;;
  *)
    cp -f "${INPUT}" "${DUMP_FILE}"
    ;;
esac

SIZE="$(wc -c < "${DUMP_FILE}" | tr -d ' ')"
if [[ "${SIZE}" -lt 100 ]]; then
  echo "ERROR: Dump too small (${SIZE} bytes)." >&2
  exit 1
fi
log "Dump size OK (${SIZE} bytes)"

log "Running pg_restore --list (TOC)"
TOC_OUT="${TMP_DIR}/toc.txt"
docker exec -i "${POSTGRES_CONTAINER}" pg_restore --list - < "${DUMP_FILE}" > "${TOC_OUT}"
if ! grep -qE 'TABLE|SCHEMA' "${TOC_OUT}"; then
  echo "ERROR: TOC missing TABLE/SCHEMA entries — dump may be corrupt." >&2
  head -n 40 "${TOC_OUT}" >&2 || true
  exit 1
fi
log "TOC OK ($(wc -l < "${TOC_OUT}" | tr -d ' ') lines)"

if [[ "${VERIFY_TEMP_DB}" == "1" ]]; then
  TEMP_DB="seim_restore_verify_$(date -u +%Y%m%d%H%M%S)_$$"
  log "Creating temporary database ${TEMP_DB}"
  docker exec -i "${POSTGRES_CONTAINER}" \
    psql -U "${POSTGRES_USER}" -d "${POSTGRES_ADMIN_DB}" -v ON_ERROR_STOP=1 \
    -c "CREATE DATABASE ${TEMP_DB} OWNER ${POSTGRES_USER};"
  restore_ok=0
  if docker exec -i "${POSTGRES_CONTAINER}" \
      pg_restore -U "${POSTGRES_USER}" -d "${TEMP_DB}" --no-owner --role="${POSTGRES_USER}" \
      < "${DUMP_FILE}"; then
    restore_ok=1
  fi
  log "Dropping temporary database ${TEMP_DB}"
  docker exec -i "${POSTGRES_CONTAINER}" \
    psql -U "${POSTGRES_USER}" -d "${POSTGRES_ADMIN_DB}" -v ON_ERROR_STOP=1 \
    -c "DROP DATABASE IF EXISTS ${TEMP_DB};"
  if [[ "${restore_ok}" -ne 1 ]]; then
    echo "ERROR: pg_restore into temporary database failed." >&2
    exit 1
  fi
  log "Temporary-database restore OK (database dropped)"
fi

log "Restore verification PASSED (non-destructive)"
