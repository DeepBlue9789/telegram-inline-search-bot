#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_NAME="telegram-search-bot"

cd "${APP_DIR}"

echo "==> Pulling latest changes from Git..."
BEFORE="$(git rev-parse HEAD)"
git pull --ff-only
AFTER="$(git rev-parse HEAD)"

if [ "${BEFORE}" = "${AFTER}" ]; then
  echo "==> Already up to date."
  exit 0
fi

if git diff --name-only "${BEFORE}" "${AFTER}" | grep -q '^requirements.txt$'; then
  echo "==> requirements.txt changed; updating Python packages..."
  "${APP_DIR}/.venv/bin/pip" install -r "${APP_DIR}/requirements.txt"
fi

echo "==> Restarting ${SERVICE_NAME}..."
sudo systemctl restart "${SERVICE_NAME}"
sudo systemctl status "${SERVICE_NAME}" --no-pager -l || true
