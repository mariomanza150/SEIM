#!/usr/bin/env bash
# Safe dotenv loader for host/operator shell scripts.
#
# Handles Windows-edited env files that bash `source` often rejects:
#   - Leading UTF-8 BOM (\xef\xbb\xbf)
#   - CRLF line endings (\r)
#   - Unquoted values containing spaces or special chars such as '('
#
# Never prints or logs secret values. If a sanitized temp file is used,
# it is chmod 600 and removed on RETURN/EXIT.
#
# Usage (from a script under scripts/):
#   # shellcheck source=load_env_file.sh
#   source "${SCRIPT_DIR}/load_env_file.sh"
#   source_env_file "/path/to/.env"
#   # or:
#   load_repo_env "${REPO_ROOT}"

# Assign KEY=VALUE from a dotenv-style file into the current shell (exported).
# Returns 0 when the file was read; 1 if the path is missing.
source_env_file() {
  local env_file="${1:-}"
  local sanitized=""
  local line key value trimmed

  if [[ -z "${env_file}" || ! -f "${env_file}" ]]; then
    return 1
  fi

  # Sanitize BOM + CR into a restrictive temp file, then parse KEY=VALUE
  # without `source` so parentheses / spaces in values cannot break bash.
  sanitized="$(mktemp)"
  chmod 600 "${sanitized}"
  # Clean temp on early return/error; path stays in function scope for RETURN.
  # Do not use EXIT here — that would replace the caller's EXIT trap.
  trap 'rm -f -- "${sanitized}"' RETURN

  # Strip a leading UTF-8 BOM on byte 1 and every CR (CRLF → LF).
  # Prefer sed when available; fall back to Python for portability.
  if command -v sed >/dev/null 2>&1; then
    # GNU and BSD sed both accept this byte pattern for BOM + CR stripping.
    sed $'1s/^\xEF\xBB\xBF//;s/\r$//' "${env_file}" >"${sanitized}"
  else
    python3 - "${env_file}" "${sanitized}" <<'PY'
import sys
src, dst = sys.argv[1], sys.argv[2]
data = open(src, "rb").read()
if data.startswith(b"\xef\xbb\xbf"):
    data = data[3:]
data = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
open(dst, "wb").write(data)
PY
  fi

  while IFS= read -r line || [[ -n "${line}" ]]; do
    # Defense in depth: drop any residual CR.
    line="${line//$'\r'/}"

    # Trim leading whitespace for blank/comment detection.
    trimmed="${line#"${line%%[![:space:]]*}"}"
    [[ -z "${trimmed}" ]] && continue
    [[ "${trimmed}" == \#* ]] && continue

    # Optional "export " prefix (common in sourced shell env files).
    if [[ "${trimmed}" =~ ^export[[:space:]]+ ]]; then
      trimmed="${trimmed#export}"
      trimmed="${trimmed#"${trimmed%%[![:space:]]*}"}"
    fi

    # Require KEY=VALUE form; ignore other lines (no shell execution).
    [[ "${trimmed}" == *=* ]] || continue
    key="${trimmed%%=*}"
    value="${trimmed#*=}"

    # Trim whitespace around the key only.
    key="${key%"${key##*[![:space:]]}"}"
    key="${key#"${key%%[![:space:]]*}"}"
    [[ "${key}" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue

    # Strip one layer of matching surrounding quotes (dotenv style).
    if [[ "${#value}" -ge 2 && "${value}" == \"*\" ]]; then
      value="${value:1:${#value}-2}"
      value="${value//\\\"/\"}"
      value="${value//\\\\/\\}"
    elif [[ "${#value}" -ge 2 && "${value}" == \'*\' ]]; then
      value="${value:1:${#value}-2}"
    fi

    # Assign + export without eval/source (safe for '(' and spaces).
    # shellcheck disable=SC2163 # key is a validated identifier; export name not $name
    printf -v "${key}" '%s' "${value}"
    export "${key?}"
  done <"${sanitized}"

  rm -f -- "${sanitized}"
  trap - RETURN
  return 0
}

# Load the first existing repo env file (local-prod → lean → prod → .env).
# Always returns 0 (missing env files are allowed; callers set their own defaults).
load_repo_env() {
  local repo_root="${1:-.}"
  local f
  for f in \
    "${repo_root}/.env.local-prod" \
    "${repo_root}/.env.lean" \
    "${repo_root}/.env.prod" \
    "${repo_root}/.env"; do
    if [[ -f "${f}" ]]; then
      source_env_file "${f}"
      return 0
    fi
  done
  return 0
}
