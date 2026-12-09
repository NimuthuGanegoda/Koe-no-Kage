#!/usr/bin/env python3
"""Koe-no-Kage Lite Mode — low-footprint text companion for modest hardware."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import yaml

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "backend"))

from providers.llm.credentials import provider_api_key
from providers.llm.llm_factory import LLMFactory

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _load_config() -> dict:
    lite_cfg = ROOT_DIR / "configs" / "lite_config.yaml"
    default_cfg = ROOT_DIR / "configs" / "character_config.yaml"
    config_path = lite_cfg if lite_cfg.exists() else default_cfg
    with open(config_path, "r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _load_history(history_file: Path, system_prompt: list[dict]) -> list[dict]:
    if history_file.exists():
        with open(history_file, "r", encoding="utf-8") as handle:
            return json.load(handle)
    return list(system_prompt)


def _save_history(history_file: Path, history: list[dict]) -> None:
    with open(history_file, "w", encoding="utf-8") as handle:
        json.dump(history, handle, indent=2)


def main() -> int:
    config = _load_config()
    companion = str(config.get("companion_name", "Miko"))
    llm_provider = str(config.get("llm_provider", "gemini"))
    llm_model = str(config.get("model", "gemini-2.5-flash"))
    api_key = provider_api_key(llm_provider, config)

    if llm_provider in {"openai", "gemini", "anthropic"} and not api_key:
        print(f"No API key configured for '{llm_provider}'.")
        api_key = input(f"Enter your {llm_provider.upper()} API key: ").strip() or None

    llm = LLMFactory.create_llm(llm_provider, llm_model, api_key=api_key)

    history_file = Path(config.get("history_file", "chat_history_lite.json"))
    default_prompt = config.get("presets", {}).get("default", {}).get(
        "system_prompt",
        f"You are {companion}, the voice of Koe-no-Kage.",
    )
    system_prompt = [{"role": "system", "content": default_prompt}]
    messages = _load_history(history_file, system_prompt)

    print(f"\n=== Koe-no-Kage Lite ({companion}) ===")
    print("Commands: 'quit' to exit, 'clear' to reset history, 'help' for commands.")

    while True:
        try:
            user_input = input("\nYou: ").strip()
            if not user_input:
                continue

            lowered = user_input.lower()
            if lowered in {"quit", "exit", "q"}:
                print(f"{companion}: Until we meet again.")
                break
            if lowered in {"clear", "reset"}:
                history_file.unlink(missing_ok=True)
                messages = list(system_prompt)
                print("Conversation history cleared.")
                continue
            if lowered in {"help", "h"}:
                print("Commands: quit | clear | help")
                continue

            messages.append({"role": "user", "content": user_input})
            print(f"{companion} is thinking...")
            try:
                response = llm.generate(messages)
                print(f"{companion}: {response}")
                messages.append({"role": "assistant", "content": response})
                _save_history(history_file, messages)
            except Exception as exc:
                logger.error("Generation failed: %s", exc)
                messages.pop()
        except (KeyboardInterrupt, EOFError):
            print(f"\n{companion}: Farewell for now.")
            break

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
