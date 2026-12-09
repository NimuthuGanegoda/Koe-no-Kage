"""Screen vision helpers and JPEG payload validation for Koe-no-Kage."""

from __future__ import annotations

import base64
import binascii
import logging
from io import BytesIO

try:
    import pyautogui

    PYAUTOGUI_AVAILABLE = True
except ImportError:
    PYAUTOGUI_AVAILABLE = False

logger = logging.getLogger(__name__)


def is_jpeg_base64(image_b64: str) -> bool:
    """Validate that an incoming image string is a well-formed JPEG under 4 MB."""
    if not isinstance(image_b64, str) or len(image_b64) > 4_000_000:
        return False
    try:
        image_bytes = base64.b64decode(image_b64, validate=True)
    except (binascii.Error, ValueError):
        return False
    return image_bytes.startswith(b"\xff\xd8\xff")


class VisionManager:
    """Optional host-side screen capture and multimodal prompt framing."""

    def __init__(self, companion_name: str = "Miko") -> None:
        self.companion_name = companion_name
        self.enabled = PYAUTOGUI_AVAILABLE
        if not self.enabled:
            logger.warning("pyautogui not installed. Host screen capture disabled.")

    def capture_screen(self) -> str | None:
        if not self.enabled:
            return None

        try:
            screenshot = pyautogui.screenshot()
            screenshot.thumbnail((1280, 720))

            buffered = BytesIO()
            screenshot.save(buffered, format="JPEG", quality=70)
            return base64.b64encode(buffered.getvalue()).decode("utf-8")
        except Exception as exc:
            logger.error("Failed to capture screen: %s", exc)
            return None

    def get_vision_prompt(self) -> str:
        return (
            f"[System: Screen vision enabled. {self.companion_name} can observe "
            "the attached screen capture for context.]"
        )
