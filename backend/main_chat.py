"""Terminal voice and text companion runner for Koe-no-Kage."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.kage_engine import KageEngine
from providers.asr.asr_continuous import listen_continuously, listen_for_wake_word
from providers.asr.audio_capture import record_push_to_talk
from providers.tts.voice_synth import play_audio, synthesize_speech

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _load_history(history_file: Path, default_prompt: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if history_file.exists():
        with open(history_file, "r", encoding="utf-8") as handle:
            return json.load(handle)
    return list(default_prompt)


def _save_history(history_file: Path, history: list[dict[str, Any]]) -> None:
    history_file.parent.mkdir(parents=True, exist_ok=True)
    with open(history_file, "w", encoding="utf-8") as handle:
        json.dump(history, handle, indent=2)


def _capture_voice_input(
    engine: KageEngine,
    audio_dir: Path,
    push_to_talk: bool,
    wake_word_enabled: bool,
) -> str | None:
    recording_path = audio_dir / "conversation.wav"
    if engine.asr is None:
        raise RuntimeError("Server-side ASR is disabled in character_config.yaml; run with --text instead.")

    if push_to_talk:
        clip = record_push_to_talk(recording_path)
        return engine.asr.transcribe(clip) if clip else None

    if wake_word_enabled:
        _, leftover = listen_for_wake_word(
            engine.asr,
            wake_word=engine.wake_word,
            output_file=recording_path,
            companion_name=engine.companion_name,
        )
        if leftover:
            return leftover

    clip = listen_continuously(
        output_file=recording_path,
        companion_name=engine.companion_name,
        wake_word=engine.wake_word,
    )
    return engine.asr.transcribe(clip) if clip else None


def run_session(text_only: bool = False, push_to_talk: bool = False, config_path: str | None = None) -> None:
    engine = KageEngine(config_path=config_path)
    companion = engine.companion_name
    history_file = Path(engine.config.get("history_file", "chat_history.json"))
    wake_word_enabled = bool(engine.config.get("wake_word_enabled", False))
    audio_dir = Path("audio")
    audio_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n========= Koe-no-Kage ({companion}) =========\n")
    if text_only:
        print("Text mode active. Type 'quit' to exit or 'clear' to reset history.")

    messages = _load_history(history_file, engine.system_prompt)

    try:
        while True:
            try:
                if text_only:
                    user_text = input("\nYou: ").strip()
                    if user_text.lower() in {"quit", "exit", "q"}:
                        print(f"{companion}: Until next time, darling.")
                        break
                    if user_text.lower() in {"clear", "reset"}:
                        if history_file.exists():
                            history_file.unlink()
                        messages = list(engine.system_prompt)
                        print("History cleared.")
                        continue
                else:
                    user_text = _capture_voice_input(
                        engine,
                        audio_dir=audio_dir,
                        push_to_talk=push_to_talk,
                        wake_word_enabled=wake_word_enabled,
                    )
                    if user_text:
                        print(f"You: {user_text}")
            except KeyboardInterrupt:
                print(f"\n{companion}: Leaving so soon? Very well.")
                break
            except Exception as exc:
                logger.error("Input capture failed: %s", exc)
                continue

            if not user_text:
                continue

            print(f"{companion} is thinking...")
            try:
                response, messages = engine.chat(
                    user_text,
                    history=messages,
                    use_memory=True,
                    use_clipboard=True,
                )
                print(f"{companion}: {response}")
                _save_history(history_file, messages)
            except Exception as exc:
                logger.error("Response generation failed: %s", exc)
                continue

            if not text_only:
                output_wav = audio_dir / f"kage_output_{uuid.uuid4().hex}.wav"
                try:
                    generated = synthesize_speech(response, output_wav)
                    if generated:
                        play_audio(generated)
                except Exception as exc:
                    logger.error("Voice playback failed: %s", exc)
                finally:
                    for fp in audio_dir.glob("*.wav"):
                        if fp.is_file():
                            fp.unlink(missing_ok=True)
    finally:
        engine.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Koe-no-Kage terminal companion")
    parser.add_argument("--text", action="store_true", help="Run in keyboard text-only mode")
    parser.add_argument("--ptt", action="store_true", help="Use push-to-talk instead of continuous VAD")
    parser.add_argument("--config", default=None, help="Path to a custom character YAML config")
    args = parser.parse_args()
    run_session(text_only=args.text, push_to_talk=args.ptt, config_path=args.config)


if __name__ == "__main__":
    main()
