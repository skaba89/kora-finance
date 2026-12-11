#!/usr/bin/env bash
# Réessaie les `docker pull` / `compose build` face aux 500 et timeouts Docker Hub.
# Usage : ./scripts/docker-pull-retry.sh [base|api|web|e2e|restore]
set -euo pipefail
cd "$(dirname "$0")/.."

ATTEMPTS="${DOCKER_PULL_ATTEMPTS:-5}"
BASE_SLEEP="${DOCKER_PULL_SLEEP_SECONDS:-12}"

retry() {
  local attempt=1
  local delay="$BASE_SLEEP"
  until "$@"; do
    if (( attempt >= ATTEMPTS )); then
      echo "Échec après ${ATTEMPTS} tentatives : $*" >&2
      return 1
    fi
    echo "Tentative ${attempt}/${ATTEMPTS} échouée pour « $* » — nouvel essai dans ${delay}s…" >&2
    sleep "$delay"
    attempt=$((attempt + 1))
    delay=$((delay * 2))
  done
}

pull_image() {
  local image="$1"
  if docker image inspect "$image" >/dev/null 2>&1; then
    echo "Image déjà présente : $image"
    return 0
  fi
  retry docker pull "$image"
}

MODE="${1:-base}"

case "$MODE" in
  base)
    pull_image postgres:16-alpine
    pull_image redis:7-alpine
    pull_image python:3.13-slim
    pull_image node:24-bookworm-slim
    ;;
  api)
    pull_image postgres:16-alpine
    pull_image redis:7-alpine
    pull_image axllent/mailpit:v1.31.3
    pull_image dxflrs/garage:v2.4.1
    pull_image python:3.13-slim
    retry docker compose --profile tools build api-tools
    ;;
  web)
    pull_image node:24-bookworm-slim
    ;;
  e2e)
    pull_image postgres:16-alpine
    pull_image redis:7-alpine
    pull_image axllent/mailpit:v1.31.3
    pull_image dxflrs/garage:v2.4.1
    pull_image python:3.13-slim
    pull_image node:24-bookworm-slim
    pull_image mcr.microsoft.com/playwright:v1.65.0-noble
    ;;
  restore)
    pull_image postgres:16-alpine
    pull_image redis:7-alpine
    pull_image dxflrs/garage:v2.4.1
    pull_image python:3.13-slim
    ;;
  *)
    echo "Usage: $0 [base|api|web|e2e|restore]" >&2
    exit 2
    ;;
esac

echo "Images prêtes ($MODE)."
