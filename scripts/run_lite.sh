#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

echo "============================================"
echo "  Koe-no-Kage (声の影) — Lite Launcher"
echo "============================================"
echo "  1) Lite text-only mode (lowest RAM/CPU)"
echo "  2) Full terminal companion (voice + memory)"
echo ""
read -r -p "Select mode [1/2] (default 1): " MODE_CHOICE

if [[ "${MODE_CHOICE:-1}" == "2" ]]; then
    python3 -u main.py --chat
else
    python3 -u scripts/lite_chat.py
fi
