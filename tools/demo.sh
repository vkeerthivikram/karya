#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p .local
if [[ ! -f .local/brief-db-password ]]; then
  openssl rand -hex 24 > .local/brief-db-password
fi
export KARYA_DEMO_DB_PASSWORD=$(cat .local/brief-db-password)
case "${1:-up}" in
  up) docker compose up --build --wait --wait-timeout 120 ;;
  down) docker compose down ;;
  *) docker compose "$@" ;;
esac
