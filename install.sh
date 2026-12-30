#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
SHARE_DIR="${HOME}/.local/share/bad-claudy"

echo "Installing bad-claudy (user-space only — no AppArmor changes yet)..."

mkdir -p "${BIN_DIR}" "${SHARE_DIR}/templates"
install -m 0755 "${SCRIPT_DIR}/bin/bad-claudy" "${BIN_DIR}/bad-claudy"
install -m 0644 "${SCRIPT_DIR}/templates/default-config.jsonc" "${SHARE_DIR}/templates/default-config.jsonc"
install -m 0644 "${SCRIPT_DIR}/README.md" "${SHARE_DIR}/README.md"

echo "[OK] Installed binary: ${BIN_DIR}/bad-claudy"
echo "[OK] Installed templates & docs: ${SHARE_DIR}"

if [[ ":${PATH}:" != *":${BIN_DIR}:"* ]]; then
  echo ""
  echo "[NOTE] ${BIN_DIR} is not in your PATH. Add this to your shell rc (~/.bashrc or ~/.zshrc):"
  echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
fi

echo ""
"${BIN_DIR}/bad-claudy" init
