"""Core orchestration engine for Koe-no-Kage."""

from __future__ import annotations

import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import yaml

_BACKEND_DIR = str(Path(__file__).resolve().parent.parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from core.hardware import HardwareDetector
from core.vision_manager import VisionManager
from managers.action_manager import ActionManager
from managers.fact_manager import FactManager
from managers.memory_manager import MemoryManager
from managers.model_manager import ModelManager
from providers.asr.asr_factory import ASRFactory
from providers.llm.credentials import provider_api_key
from providers.llm.llm_factory import LLMFactory

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "character_config.yaml"

SUPPORTED_PROVIDERS = {
    "neocortex",
    "gemini",
    "openai",
    "anthropic",
    "google_account",
    "chatgpt_account",
    "claude_account",
    "ollama",
    "openvino",
    "cpu_legacy",
    "llama_cpp",
}

DEFAULT_PROVIDER_MODELS = {
    "neocortex": "neocortex-core",
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4.1-mini",
    "anthropic": "claude-sonnet-4-5",
    "google_account": "gemini-2.5-flash",
    "chatgpt_account": "gpt-5.2-codex",
    "claude_account": "sonnet",
    "ollama": "llama3",
}


class KageEngine:
    """Central runtime coordinating persona, LLM routing, memory, vision, ASR, and actions."""

    def __init__(self, config_path: str | os.PathLike[str] | None = None) -> None:
        self.config_path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
        with open(self.config_path, "r", encoding="utf-8") as handle:
            self.config: dict[str, Any] = yaml.safe_load(handle) or {}

        self.companion_name: str = str(self.config.get("companion_name", "Miko"))
        self.wake_word: str = str(self.config.get("wake_word", "miko"))

        # Hardware detection & backend resolution
        self.detector = HardwareDetector()
        self.hw_config = self.detector.get_hardware_config()

        self.backend = self.config.get("backend_preference", "auto")
        if self.backend == "auto":
            self.backend = self.hw_config["backend"]

        # Optional server-side ASR (gracefully degrades to browser Web Speech if
        # local Whisper/GGUF dependencies are not installed).
        self.asr_path = self.config.get("local_asr_path", "base.en")
        self.asr_enabled = bool(self.config.get("asr_enabled", True))
        self.asr = None
        if self.asr_enabled:
            try:
                self.asr = ASRFactory.create_asr(self.backend, self.asr_path)
            except Exception as exc:
                logger.warning(
                    "Local ASR unavailable (%s); falling back to browser speech recognition.",
                    exc,
                )
                self.asr = None

        # LLM provider selection & initialization
        self.model_manager = ModelManager()
        self.llm_path = self.config.get("local_llm_path", "models/kage-llm")
        self.llm_provider = self._resolve_provider(self.config.get("llm_provider", "auto"))

        if self.llm_provider in {"openvino", "cpu_legacy", "llama_cpp"}:
            self.real_llm_path = self.model_manager.find_model(self.llm_path, self.llm_provider)
        else:
            self.real_llm_path = self.config.get("model") or DEFAULT_PROVIDER_MODELS.get(
                self.llm_provider, "gemini-2.5-flash"
            )

        self.api_key = self._provider_api_key(self.llm_provider)
        self.llm = LLMFactory.create_llm(
            self.llm_provider,
            self.real_llm_path,
            api_key=self.api_key,
            openvino_device=self.hw_config.get("openvino_device", "CPU"),
        )

        # Persistent vector memory & user-fact profile
        db_path = str(PROJECT_ROOT / "chroma_db")
        self.memory_db = MemoryManager(db_path=db_path)

        facts_path = str(PROJECT_ROOT / "configs" / "user_facts.json")
        self.fact_manager = FactManager(storage_path=facts_path)

        # Tooling & screen awareness
        # Disabled by default when embedded inside NeoCortex so OS actions stay
        # strictly capability-gated via neocortex-core -> neocortex-tool-broker.
        self.local_actions_enabled: bool = bool(self.config.get("local_actions_enabled", False))
        self.fact_extraction_enabled: bool = bool(
            self.config.get("fact_extraction_enabled", self.llm_provider != "neocortex")
        )
        self.action_manager = ActionManager(companion_name=self.companion_name)
        self.vision_manager = VisionManager(companion_name=self.companion_name)

        # Bounded thread pool for background fact extraction
        self._fact_executor = ThreadPoolExecutor(max_workers=2)

        default_preset = self.config.get("presets", {}).get("default", {})
        self.system_prompt_content: str = default_preset.get(
            "system_prompt",
            f"You are {self.companion_name}, the voice of Koe-no-Kage.",
        )
        self.system_prompt = [{"role": "system", "content": self.system_prompt_content}]

    def _resolve_provider(self, configured: str) -> str:
        if configured != "auto":
            return configured
        if self.backend == "cuda":
            return "openai"
        if self.backend == "openvino":
            return "openvino"
        if self.backend in {"mps", "rocm", "cpu_modern"}:
            return "llama_cpp"
        return "cpu_legacy"

    def _provider_api_key(self, provider: str) -> str | None:
        """Read credentials from environment variables first, never from browser input."""
        return provider_api_key(provider, self.config)

    def switch_model(self, provider: str, model_name: str | None = None) -> str:
        """Switch the active LLM provider and model at runtime."""
        logger.info("Switching LLM provider=%s model=%s", provider, model_name)

        if provider not in SUPPORTED_PROVIDERS:
            raise ValueError(f"Unsupported provider: {provider}")

        self.llm_provider = provider
        if model_name:
            self.real_llm_path = model_name
        elif provider in DEFAULT_PROVIDER_MODELS:
            self.real_llm_path = DEFAULT_PROVIDER_MODELS[provider]
        else:
            self.real_llm_path = self.config.get("local_llm_path", "models/kage-llm")

        api_key = self._provider_api_key(self.llm_provider)
        self.llm = LLMFactory.create_llm(
            self.llm_provider,
            self.real_llm_path,
            api_key=api_key,
            openvino_device=self.hw_config.get("openvino_device", "CPU"),
        )
        return f"Switched to {provider} ({self.real_llm_path})"

    def chat(
        self,
        user_text: str,
        history: list[dict[str, Any]] | None = None,
        use_memory: bool = True,
        use_clipboard: bool = False,
        use_vision: bool = False,
        image_b64: str | None = None,
    ) -> tuple[str, list[dict[str, Any]]]:
        working_history = list(self.system_prompt) if history is None else list(history)
        if not any(msg.get("role") == "system" for msg in working_history):
            working_history = list(self.system_prompt) + working_history

        if self.local_actions_enabled and not any(
            "active companion assistant" in str(msg.get("content", "")).lower()
            for msg in working_history
            if msg.get("role") == "system"
        ):
            working_history.append(
                {"role": "system", "content": self.action_manager.get_system_prompt_addition()}
            )

        working_history.append({"role": "system", "content": self.fact_manager.get_fact_prompt()})

        final_user_msg = user_text
        if use_memory and self.llm_provider != "neocortex":
            past_context = self.memory_db.get_context(user_text, n_results=3)
            if past_context:
                final_user_msg = (
                    f"Relevant past memories:\n{past_context}\n\n"
                    f"User's current message: {user_text}"
                )

        if use_clipboard:
            try:
                import pyperclip

                clip_text = pyperclip.paste()
                if clip_text and clip_text.strip():
                    working_history.append(
                        {
                            "role": "system",
                            "content": f"[System: User's clipboard excerpt: '{clip_text[:500]}']",
                        }
                    )
            except Exception as exc:
                logger.debug("Clipboard read skipped: %s", exc)

        if image_b64:
            working_history.append(
                {
                    "role": "system",
                    "content": (
                        "The user explicitly shared a screen capture. "
                        "Use it as visual context for the current request."
                    ),
                }
            )
        elif use_vision and self.vision_manager.enabled:
            image_b64 = self.vision_manager.capture_screen()
            if image_b64:
                working_history.append(
                    {"role": "system", "content": self.vision_manager.get_vision_prompt()}
                )

        working_history.append({"role": "user", "content": final_user_msg})
        raw_response = self.llm.generate(working_history, image_b64=image_b64)

        if self.local_actions_enabled:
            clean_response, action_result = self.action_manager.parse_and_execute(raw_response)
        else:
            clean_response, action_result = raw_response, None

        self.memory_db.add_memory(user_text, "user")
        self.memory_db.add_memory(clean_response, "assistant")

        # Never fire a stray background JSON-extraction turn into neocortex-core;
        # NeoCortex owns its own session state and OS orchestration loop.
        if self.fact_extraction_enabled and self.llm_provider != "neocortex":
            self._fact_executor.submit(
                self.fact_manager.extract_and_update, user_text, clean_response, self.llm
            )

        working_history.append({"role": "assistant", "content": clean_response})
        if action_result:
            working_history.append(
                {"role": "system", "content": f"[Action Result: {action_result}]"}
            )

        return clean_response, working_history

    def close(self) -> None:
        """Release background worker resources cleanly."""
        self._fact_executor.shutdown(wait=False)
