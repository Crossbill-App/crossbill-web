#!/bin/bash
# Shared production endpoints and helpers, sourced by clone-production-db.sh and
# backup-production.sh. Not executable on its own.
#
# Production is configured from the environment alone:
#   - PRODUCTION_DATABASE_URL   postgresql://user:password@host:port/database
#   - PRODUCTION_S3_ENDPOINT_URL, PRODUCTION_S3_BUCKET_NAME, PRODUCTION_S3_REGION,
#     PRODUCTION_S3_ACCESS_KEY_ID, PRODUCTION_S3_SECRET_ACCESS_KEY
#                               needed only when book files are copied.

LIB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${LIB_DIR}/../.." && pwd)"

require_tools() {
  local tool
  for tool in "$@"; do
    command -v "$tool" >/dev/null || {
      echo "Missing ${tool}." >&2
      exit 1
    }
  done
}

# Strips the userinfo from a connection URL so it can be printed safely.
redact() {
  echo "$1" | sed -E 's#(://)[^/@]*@#\1<credentials>@#'
}

# Reads one key out of the root .env. Sourcing the whole file is not safe — not
# all of its values are shell-quoted.
env_value() {
  [ -f "${REPO_ROOT}/.env" ] || return 0
  sed -n "s/^$1=//p" "${REPO_ROOT}/.env" | tail -n 1 | sed -E 's/^["'"'"']//; s/["'"'"']$//'
}

# Fails unless PRODUCTION_DATABASE_URL is set.
require_production_database_url() {
  [ -n "${PRODUCTION_DATABASE_URL:-}" ] || {
    echo "Set PRODUCTION_DATABASE_URL to the production database." >&2
    exit 1
  }
}

# Fails unless every PRODUCTION_S3_* variable is set. $1 is the script's flag
# for leaving book files out.
require_production_s3() {
  local no_files_flag="$1" name missing=()
  for name in PRODUCTION_S3_ENDPOINT_URL PRODUCTION_S3_BUCKET_NAME PRODUCTION_S3_REGION \
    PRODUCTION_S3_ACCESS_KEY_ID PRODUCTION_S3_SECRET_ACCESS_KEY; do
    [ -n "${!name:-}" ] || missing+=("$name")
  done
  [ "${#missing[@]}" -eq 0 ] && return 0
  echo "Set ${missing[*]} to production's book storage," >&2
  echo "or pass ${no_files_flag} to leave book files out." >&2
  exit 1
}

# Runs the aws CLI with one endpoint's credentials, isolated from any ambient
# AWS_PROFILE / SSO session that would otherwise take precedence.
aws_with() {
  local key="$1" secret="$2" region="$3" endpoint="$4"
  shift 4
  env -u AWS_PROFILE -u AWS_SESSION_TOKEN -u AWS_DEFAULT_PROFILE \
    AWS_ACCESS_KEY_ID="$key" AWS_SECRET_ACCESS_KEY="$secret" AWS_DEFAULT_REGION="$region" \
    aws --endpoint-url "$endpoint" "$@"
}

aws_prod() {
  aws_with "$PRODUCTION_S3_ACCESS_KEY_ID" "$PRODUCTION_S3_SECRET_ACCESS_KEY" \
    "$PRODUCTION_S3_REGION" "$PRODUCTION_S3_ENDPOINT_URL" "$@"
}

# Fails early when the local pg_dump cannot read the server at $1: pg_dump
# refuses a server newer than itself, and the error it gives is easy to misread
# as a connection problem.
require_pg_dump_at_least_server() {
  local remote_major dump_major
  remote_major="$(psql "$1" -tAc 'SHOW server_version_num' | cut -c1-2)"
  dump_major="$(pg_dump --version | sed -E 's/.* ([0-9]+).*/\1/')"
  if [ "$dump_major" -lt "$remote_major" ]; then
    echo "pg_dump is version ${dump_major} but production runs PostgreSQL ${remote_major}." >&2
    echo "Install PostgreSQL ${remote_major} client tools or newer." >&2
    exit 1
  fi
}
