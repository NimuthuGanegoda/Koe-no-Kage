#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

echo "============================================"
echo "  Koe-no-Kage — Lite Mode Setup"
echo "============================================"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 not found. Please install Python 3.10+."
    exit 1
fi

python3 -m pip install -r requirements/lite_requirements.txt
mkdir -p audio models

echo "Lite Mode setup complete."
echo "Run './scripts/run_lite.sh' or 'python3 scripts/lite_chat.py' to start."
