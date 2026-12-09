"""Voice synthesis and playback interface for Koe-no-Kage (GPT-SoVITS HTTP backend)."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
import yaml

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "character_config.yaml"
DEFAULT_TTS_URL = "http://127.0.0.1:9880/tts"


@dataclass(frozen=True)
class VoiceProfile:
    """Reference voice parameters sent to the external synthesis server."""

    text_lang: str = "en"
    prompt_lang: str = "en"
    ref_audio_path: str = ""
    prompt_text: str = ""


def _load_voice_profile(config_path: Path | None = None) -> VoiceProfile:
    target = config_path or DEFAULT_CONFIG_PATH
    if not target.exists():
        return VoiceProfile()

    with open(target, "r", encoding="utf-8") as handle:
        raw: dict[str, Any] = yaml.safe_load(handle) or {}

    section = raw.get("tts_config") or {}
    return VoiceProfile(
        text_lang=str(section.get("text_lang", "en")),
        prompt_lang=str(section.get("prompt_lang", "en")),
        ref_audio_path=str(section.get("ref_audio_path", "")).strip(),
        prompt_text=str(section.get("prompt_text", "")).strip(),
    )


def resolve_tts_url() -> str:
    return (
        os.environ.get("KAGE_TTS_URL")
        or os.environ.get("SOVITS_URL")
        or DEFAULT_TTS_URL
    )


class VoiceSynthesizer:
    """Client for synthesizing dialogue audio via an external GPT-SoVITS endpoint."""

    def __init__(
        self,
        endpoint: str | None = None,
        profile: VoiceProfile | None = None,
        config_path: Path | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.endpoint = endpoint or resolve_tts_url()
        self.profile = profile if profile is not None else _load_voice_profile(config_path)
        self.timeout = timeout

    def is_configured(self) -> bool:
        ref = self.profile.ref_audio_path
        return bool(ref) and not ref.startswith("REPLACE_WITH_")

    def synthesize(self, text: str, output_path: str | os.PathLike[str]) -> str | None:
        if not text or not text.strip():
            return None

        if not self.is_configured():
            logger.debug("TTS skipped: ref_audio_path is unset or still a placeholder.")
            return None

        payload = {
            "text": text,
            "text_lang": self.profile.text_lang,
            "ref_audio_path": self.profile.ref_audio_path,
            "prompt_text": self.profile.prompt_text,
            "prompt_lang": self.profile.prompt_lang,
        }

        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)

        try:
            response = requests.post(self.endpoint, json=payload, timeout=self.timeout)
            response.raise_for_status()
            destination.write_bytes(response.content)
            return str(destination)
        except Exception as exc:
            logger.warning("Voice synthesis unavailable (%s): %s", self.endpoint, exc)
            return None


def synthesize_speech(
    text: str,
    output_wav_path: str | os.PathLike[str] = "output.wav",
    config_path: Path | None = None,
) -> str | None:
    """Convenience helper that synthesizes speech to a WAV file."""
    return VoiceSynthesizer(config_path=config_path).synthesize(text, output_wav_path)


def play_audio(path: str | os.PathLike[str]) -> None:
    """Play a local audio file synchronously on the host's default output device."""
    import sounddevice as sd
    import soundfile as sf

    samples, samplerate = sf.read(str(path))
    sd.play(samples, samplerate)
    sd.wait()
