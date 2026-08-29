#!/usr/bin/env bash
#
# setup-download-path.sh
#
# Portable, per-machine setup for the movies download folder used by
# torrent-service. Each developer's machine has a different home directory
# (macOS: /Users/xxx, Linux: /home/xxx), so this script:
#
#   1. Figures out a sensible default DOWNLOAD_PATH for the current OS,
#      unless one is already set (env var, or already in .env).
#   2. Writes DOWNLOAD_PATH into the project's .env file, so
#      docker-compose.yml can reference ${DOWNLOAD_PATH} instead of a
#      hardcoded, machine-specific path.
#   3. Creates the folder on disk and verifies it's writable.
#
# Safe to re-run — it won't overwrite an already-set DOWNLOAD_PATH in .env
# unless you pass --force.
#
# Usage:
#   ./scripts/setup-download-path.sh
#   ./scripts/setup-download-path.sh --force            # overwrite existing .env entry
#   DOWNLOAD_PATH=/custom/path ./scripts/setup-download-path.sh   # explicit override
#
set -euo pipefail

# Resolve paths relative to this script's location, not the caller's cwd,
# so it works the same whether run from repo root or from scripts/.
#
# Layout assumed:
#   repo-root/
#     scripts/setup-download-path.sh              <- this file
#     infrastructure/docker/docker-compose.yml     <- Compose auto-loads .env from here
#
# Compose only auto-loads a .env file sitting in the SAME directory as
# docker-compose.yml, so we write there explicitly rather than next to
# this script.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_DIR="${COMPOSE_DIR:-${PROJECT_ROOT}/infrastructure/docker}"
ENV_FILE="${COMPOSE_DIR}/.env"

if [[ ! -d "${COMPOSE_DIR}" ]]; then
  echo "ERROR: expected the compose folder at ${COMPOSE_DIR} but it doesn't exist." >&2
  echo "If your docker-compose.yml lives somewhere else, set COMPOSE_DIR explicitly:" >&2
  echo "  COMPOSE_DIR=/path/to/compose/folder ${BASH_SOURCE[0]}" >&2
  exit 1
fi

FORCE=0
if [[ "${1:-}" == "--force" ]]; then
  FORCE=1
fi

# --- 1. Figure out the default path for this OS ---------------------------
detect_default_path() {
  case "$(uname -s)" in
    Darwin)
      echo "${HOME}/Desktop/nightflex/movies"
      ;;
    Linux)
      echo "${HOME}/nightflex/movies"
      ;;
    MINGW*|MSYS*|CYGWIN*)
      # Git Bash / WSL-style paths on Windows
      echo "${HOME}/nightflex/movies"
      ;;
    *)
      echo "${HOME}/nightflex/movies"
      ;;
  esac
}

# --- 2. Determine the DOWNLOAD_PATH to use ---------------------------------
# Priority: explicit env var > existing .env entry > OS-based default.
EXISTING_FROM_ENV_FILE=""
if [[ -f "${ENV_FILE}" ]]; then
  EXISTING_FROM_ENV_FILE="$(grep -E '^DOWNLOAD_PATH=' "${ENV_FILE}" 2>/dev/null | tail -n1 | cut -d'=' -f2- || true)"
fi

if [[ -n "${DOWNLOAD_PATH:-}" ]]; then
  RESOLVED_PATH="${DOWNLOAD_PATH}"
  SOURCE="explicit environment variable"
elif [[ -n "${EXISTING_FROM_ENV_FILE}" ]]; then
  RESOLVED_PATH="${EXISTING_FROM_ENV_FILE}"
  SOURCE="existing .env entry"
else
  RESOLVED_PATH="$(detect_default_path)"
  SOURCE="auto-detected default for $(uname -s)"
fi

echo "DOWNLOAD_PATH: ${RESOLVED_PATH}  (source: ${SOURCE})"

# --- 3. Write it into .env --------------------------------------------------
if [[ ! -f "${ENV_FILE}" ]]; then
  touch "${ENV_FILE}"
fi

if grep -qE '^DOWNLOAD_PATH=' "${ENV_FILE}" 2>/dev/null; then
  if [[ "${FORCE}" -eq 1 || -n "${DOWNLOAD_PATH:-}" ]]; then
    # Replace the existing line in place. grep -v exits 1 if every line
    # matched (i.e. nothing is left) — that's not an error here, so we
    # guard it with `|| true` to avoid tripping `set -e`.
    tmp_file="$(mktemp)"
    grep -vE '^DOWNLOAD_PATH=' "${ENV_FILE}" > "${tmp_file}" || true
    echo "DOWNLOAD_PATH=${RESOLVED_PATH}" >> "${tmp_file}"
    mv "${tmp_file}" "${ENV_FILE}"
    echo "Updated DOWNLOAD_PATH in ${ENV_FILE}"
  else
    echo "DOWNLOAD_PATH already set in ${ENV_FILE} — leaving as is (use --force to overwrite)."
  fi
else
  echo "DOWNLOAD_PATH=${RESOLVED_PATH}" >> "${ENV_FILE}"
  echo "Added DOWNLOAD_PATH to ${ENV_FILE}"
fi

# --- 4. Create the folder and verify it's usable ---------------------------
if [[ -e "${RESOLVED_PATH}" && ! -d "${RESOLVED_PATH}" ]]; then
  echo "ERROR: ${RESOLVED_PATH} already exists and is not a directory." >&2
  exit 1
fi

mkdir -p "${RESOLVED_PATH}"

if [[ ! -w "${RESOLVED_PATH}" ]]; then
  echo "ERROR: ${RESOLVED_PATH} exists but is not writable by $(whoami)." >&2
  exit 1
fi

echo "OK: ${RESOLVED_PATH} exists and is writable."
df -h "${RESOLVED_PATH}" 2>/dev/null | tail -n +1 || true

echo ""
echo "Done. docker-compose.yml can now reference \${DOWNLOAD_PATH} and it will"
echo "resolve correctly on this machine via ${ENV_FILE}."
