#!/usr/bin/env bash
# Encrypted offsite PostgreSQL backup (custom format + age encryption).
#
# Flow:
#   1. pg_dump --format=custom (-Fc) from the running Postgres container
#   2. Encrypt with age (authenticated encryption; OpenSSL-free)
#   3. Upload ciphertext to a private offsite prefix (S3 by default)
#
# Never commit private keys. Set placeholders from env.example / host .env only.
#
# Prerequisites: docker, age, aws CLI v2 (when BACKUP_OFFSITE_URI uses s3://)
#
# Example crontab (host paths are local to the operator machine — do not commit them):
#   0 2 * * * /opt/seim/scripts/backup_db_encrypted_offsite.sh >> /var/log/seim-db-backup-enc.log 2>&1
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

POSTGRES_CONTAINER="${POSTGRES_CONTAINER:-seim-db-local-prod}"
POSTGRES_USER="${POSTGRES_USER:-seimuser}"
POSTGRES_DB="${POSTGRES_DB:-seim_prod}"
AWS_S3_REGION_NAME="${AWS_S3_REGION_NAME:-us-east-1}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
# age recipient (public key). Example: age1xxxxxxxx
AGE_RECIPIENT="${AGE_RECIPIENT:?Set AGE_RECIPIENT to an age public key (never commit the identity)}"
# Offsite destination. Examples:
#   s3://your-seim-backup-bucket/db_backups_encrypted
#   Leave unset to keep ciphertext only under BACKUP_LOCAL_DIR (still encrypted).
BACKUP_OFFSITE_URI="${BACKUP_OFFSITE_URI:-}"
BACKUP_LOCAL_DIR="${BACKUP_LOCAL_DIR:-${REPO_ROOT}/backups/encrypted}"

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TMP_DIR="$(mktemp -d)"
DUMP_FILE="${TMP_DIR}/${POSTGRES_DB}_${TIMESTAMP}.dump"
ENC_NAME="${POSTGRES_DB}_${TIMESTAMP}.dump.age"
ENC_FILE="${TMP_DIR}/${ENC_NAME}"

cleanup() {
  rm -rf "${TMP_DIR}"
}
trap cleanup EXIT

log() { echo "[$(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"; }

if ! command -v age >/dev/null 2>&1; then
  echo "ERROR: age is required (https://github.com/FiloSottile/age). Install age before running encrypted backups." >&2
  exit 1
fi

if ! docker ps --format '{{.Names}}' | grep -qx "${POSTGRES_CONTAINER}"; then
  echo "ERROR: Postgres container '${POSTGRES_CONTAINER}' is not running." >&2
  exit 1
fi

mkdir -p "${BACKUP_LOCAL_DIR}"

log "Starting encrypted DB backup (${POSTGRES_DB} @ ${POSTGRES_CONTAINER})"

docker exec "${POSTGRES_CONTAINER}" \
  pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" --format=custom \
  > "${DUMP_FILE}"

DUMP_SIZE="$(wc -c < "${DUMP_FILE}" | tr -d ' ')"
if [[ "${DUMP_SIZE}" -lt 100 ]]; then
  echo "ERROR: Dump looks empty (${DUMP_SIZE} bytes)." >&2
  exit 1
fi

# Quick TOC sanity before encrypting (non-destructive).
docker exec -i "${POSTGRES_CONTAINER}" pg_restore --list - < "${DUMP_FILE}" >/dev/null

age -r "${AGE_RECIPIENT}" -o "${ENC_FILE}" "${DUMP_FILE}"
ENC_SIZE="$(wc -c < "${ENC_FILE}" | tr -d ' ')"
cp -f "${ENC_FILE}" "${BACKUP_LOCAL_DIR}/${ENC_NAME}"
log "Encrypted ${DUMP_SIZE} → ${ENC_SIZE} bytes → ${BACKUP_LOCAL_DIR}/${ENC_NAME}"

if [[ -n "${BACKUP_OFFSITE_URI}" ]]; then
  case "${BACKUP_OFFSITE_URI}" in
    s3://*)
      AWS_BACKUP_BUCKET="${AWS_BACKUP_BUCKET:-}"
      DEST="${BACKUP_OFFSITE_URI%/}/${ENC_NAME}"
      aws s3 cp "${ENC_FILE}" "${DEST}" \
        --region "${AWS_S3_REGION_NAME}" \
        --only-show-errors
      log "Uploaded ciphertext to ${DEST}"

      if [[ "${SKIP_RETENTION:-0}" != "1" ]]; then
        PREFIX="${BACKUP_OFFSITE_URI%/}/"
        log "Applying ${BACKUP_RETENTION_DAYS}-day retention under ${PREFIX}"
        CUTOFF_EPOCH="$(date -u -d "${BACKUP_RETENTION_DAYS} days ago" +%s 2>/dev/null || date -u -v-"${BACKUP_RETENTION_DAYS}"d +%s)"
        aws s3 ls "${PREFIX}" --region "${AWS_S3_REGION_NAME}" | while read -r line; do
          obj_date="$(echo "${line}" | awk '{print $1}')"
          obj_time="$(echo "${line}" | awk '{print $2}')"
          obj_name="$(echo "${line}" | awk '{print $4}')"
          [[ -z "${obj_name}" ]] && continue
          [[ "${obj_name}" != *.age ]] && continue
          obj_epoch="$(date -u -d "${obj_date} ${obj_time}" +%s 2>/dev/null || date -u -j -f "%Y-%m-%d %H:%M:%S" "${obj_date} ${obj_time}" +%s 2>/dev/null || echo 0)"
          if [[ "${obj_epoch}" -gt 0 && "${obj_epoch}" -lt "${CUTOFF_EPOCH}" ]]; then
            log "  Deleting expired: ${obj_name}"
            aws s3 rm "${PREFIX}${obj_name}" --region "${AWS_S3_REGION_NAME}" --only-show-errors
          fi
        done
      fi
      ;;
    *)
      echo "ERROR: Unsupported BACKUP_OFFSITE_URI scheme (use s3://… or leave empty for local-only)." >&2
      exit 1
      ;;
  esac
else
  log "BACKUP_OFFSITE_URI unset — ciphertext kept locally only"
fi

log "Encrypted backup finished OK"
