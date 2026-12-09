#!/usr/bin/env python3
"""Unified CLI launcher for Koe-no-Kage (声の影)."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Koe-no-Kage (声の影) — Shadow of Voice AI Companion"
    )
    parser.add_argument("--web", action="store_true", help="Run the FastAPI Web API server")
    parser.add_argument("--chat", action="store_true", help="Run the terminal voice companion")
    parser.add_argument("--text", action="store_true", help="Run the terminal text-only companion")
    parser.add_argument("--ptt", action="store_true", help="Use push-to-talk in terminal voice mode")
    args = parser.parse_args()

    if args.web:
        print("Starting Koe-no-Kage Web API...")
        return subprocess.call([sys.executable, str(ROOT_DIR / "backend" / "api.py")])

    if args.chat or args.text:
        print("Starting Koe-no-Kage Terminal Companion...")
        cmd = [sys.executable, str(ROOT_DIR / "backend" / "main_chat.py")]
        if args.text:
            cmd.append("--text")
        if args.ptt:
            cmd.append("--ptt")
        return subprocess.call(cmd)

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
