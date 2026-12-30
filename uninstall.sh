#!/usr/bin/env bash
set -euo pipefail

BIN_PATH="${HOME}/.local/bin/bad-claudy"
SHARE_DIR="${HOME}/.local/share/bad-claudy"

if [[ -x "${BIN_PATH}" ]]; then
  "${BIN_PATH}" uninstall || true
  rm -f "${BIN_PATH}"
  echo "[OK] Removed ${BIN_PATH}"
fi

if [[ -d "${SHARE_DIR}" ]]; then
  rm -rf "${SHARE_DIR}"
  echo "[OK] Removed ${SHARE_DIR}"
fi

echo "Done. Your config (~/.config/bad-claudy) was preserved."
echo "Run 'rm -rf ~/.config/bad-claudy' if you want to remove it too."
