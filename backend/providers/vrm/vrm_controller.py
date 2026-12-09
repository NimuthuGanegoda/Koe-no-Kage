"""3D VRM expression state controller for Koe-no-Kage."""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class VRMController:
    """Manages VRM avatar expression blendshapes and speaking state."""

    def __init__(self) -> None:
        self.state: dict[str, Any] = {
            "expression": "neutral",
            "mouth_open": 0.0,
            "look_at": [0, 0, 0],
            "is_speaking": False,
        }

    def get_expression_from_text(self, text: str) -> str:
        """Select a VRM blendshape preset based on dialogue cues."""
        lowered = text.lower()
        if any(
            cue in lowered
            for cue in ("happy", "delightful", "amusing", "splendid", "darling", "good boy", "love", "fun")
        ):
            return "joy"
        if any(cue in lowered for cue in ("sad", "sorry", "unfortunate", "pity", "regret")):
            return "sorrow"
        if any(cue in lowered for cue in ("angry", "stop", "enough", "foolish", "bad boy", "hmph")):
            return "angry"
        if any(cue in lowered for cue in ("surprise", "my my", "oh?", "what?", "unexpected", "wow")):
            return "surprised"
        return "neutral"

    def get_vrm_state(self) -> dict[str, Any]:
        return self.state

    def update_vrm_state(self, response_text: str) -> dict[str, Any]:
        self.state["expression"] = self.get_expression_from_text(response_text)
        return self.state
