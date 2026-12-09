"""Native AF_UNIX IPC provider connecting Koe-no-Kage to neocortex-core.

Speaks NeoCortex Protocol v1 (big-endian u32 length-prefixed JSON envelopes)
over the local user runtime socket. Fails closed when neocortex-core is offline
and never performs automatic local-to-cloud failover.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import struct
import uuid
from pathlib import Path
from typing import Any

from .llm_provider import LLMProvider

logger = logging.getLogger(__name__)

PROTOCOL_VERSION = 1
DEFAULT_MAX_FRAME = 1024 * 1024
COMPONENT_NAME = "koe-no-kage"
COMPONENT_VERSION = "2.0.0"


def resolve_core_socket_path(socket_path: str | os.PathLike[str] | None = None) -> Path:
    """Resolve neocortex-core's AF_UNIX socket path using XDG runtime conventions."""
    if socket_path:
        return Path(socket_path)
    env_override = os.environ.get("NEOCORTEX_CORE_SOCKET")
    if env_override:
        return Path(env_override)
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime_dir:
        uid = os.getuid() if hasattr(os, "getuid") else 1000
        runtime_dir = f"/run/user/{uid}"
    return Path(runtime_dir) / "neocortex" / "core.sock"


def _extract_latest_user_text(messages: list[dict[str, Any]]) -> str:
    for msg in reversed(messages):
        if msg.get("role") != "user":
            continue
        content = msg.get("content", "")
        if isinstance(content, list):
            parts = [
                str(item.get("text", ""))
                for item in content
                if isinstance(item, dict) and item.get("type") in {"text", "input_text", "output_text"}
            ]
            return "\n".join(p for p in parts if p).strip()
        return str(content).strip()
    return ""


class NeoCortexLLM(LLMProvider):
    """Routes Koe-no-Kage turns through neocortex-core over AF_UNIX IPC."""

    def __init__(
        self,
        model_name: str = "neocortex-core",
        socket_path: str | os.PathLike[str] | None = None,
        timeout: float = 30.0,
        max_frame: int = DEFAULT_MAX_FRAME,
    ) -> None:
        self.model_name = model_name or "neocortex-core"
        self.socket_path = resolve_core_socket_path(socket_path)
        self.timeout = timeout
        self.max_frame = max_frame

    @staticmethod
    def _recv_exact(sock: socket.socket, count: int) -> bytes:
        chunks: list[bytes] = []
        remaining = count
        while remaining > 0:
            chunk = sock.recv(min(remaining, 65536))
            if not chunk:
                raise ConnectionError("NeoCortex IPC connection closed unexpectedly.")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _send_frame(self, sock: socket.socket, kind: str, body: dict[str, Any]) -> None:
        envelope = {
            "protocol": PROTOCOL_VERSION,
            "request_id": str(uuid.uuid4()),
            "kind": kind,
            "body": body,
        }
        payload = json.dumps(envelope).encode("utf-8")
        if len(payload) > self.max_frame:
            raise ValueError(f"Outbound frame exceeds max_frame ({len(payload)} > {self.max_frame})")
        sock.sendall(struct.pack(">I", len(payload)) + payload)

    def _read_frame(self, sock: socket.socket, max_frame: int) -> dict[str, Any]:
        header = self._recv_exact(sock, 4)
        frame_len = struct.unpack(">I", header)[0]
        # Enforce frame length limit strictly before reading/allocating the payload.
        if frame_len == 0 or frame_len > max_frame:
            raise ValueError(f"Refused invalid NeoCortex IPC frame length: {frame_len}")
        raw_payload = self._recv_exact(sock, frame_len)
        return json.loads(raw_payload.decode("utf-8"))

    def _exchange(self, prompt_text: str) -> str:
        if not hasattr(socket, "AF_UNIX"):
            return "NeoCortex AF_UNIX IPC is only supported on Unix hosts."

        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        try:
            sock.connect(str(self.socket_path))

            # 1. Handshake (component claim is logging-only; kernel SO_PEERCRED governs auth)
            self._send_frame(
                sock,
                "hello",
                {"component": COMPONENT_NAME, "version": COMPONENT_VERSION},
            )
            hello_reply = self._read_frame(sock, self.max_frame)
            if hello_reply.get("kind") != "hello.ok":
                return f"NeoCortex IPC handshake failed: {hello_reply.get('body', hello_reply)}"

            negotiated_max = int(hello_reply.get("body", {}).get("max_frame", self.max_frame))
            active_max_frame = min(self.max_frame, max(1024, negotiated_max))

            # 2. Send user turn
            self._send_frame(sock, "user.message", {"text": prompt_text})

            # 3. Collect streamed response and any capability-gated tool reports
            output_parts: list[str] = []
            while True:
                frame = self._read_frame(sock, active_max_frame)
                kind = frame.get("kind")
                body = frame.get("body", {})

                if kind == "assistant.delta":
                    delta = body.get("text", "")
                    if delta:
                        output_parts.append(str(delta))
                elif kind == "action.result":
                    tool_name = body.get("tool", "tool")
                    res = body.get("result")
                    if isinstance(res, dict):
                        tool_text = res.get("output", "")
                    else:
                        tool_text = str(res or "")
                    if tool_text:
                        output_parts.append(f"\n[{tool_name}]: {tool_text}")
                elif kind == "error":
                    message = body.get("message", "Unknown NeoCortex error")
                    return f"NeoCortex error: {message}"
                elif kind == "assistant.done":
                    break

            return "".join(output_parts).strip() or "NeoCortex completed with no text output."
        finally:
            sock.close()

    def generate(self, messages: list, image_b64: str | None = None) -> str:
        prompt_text = _extract_latest_user_text(messages)
        if not prompt_text:
            return "No message provided."

        if image_b64:
            logger.debug("NeoCortex IPC currently accepts text turns; ignoring attached image frame.")

        if not self.socket_path.exists():
            return (
                f"neocortex-core is not running (socket not found at {self.socket_path}). "
                "Start neocortex-core or explicitly switch providers in the companion UI."
            )

        try:
            return self._exchange(prompt_text)
        except Exception as exc:
            logger.error("NeoCortex IPC exchange failed: %s", exc)
            return f"NeoCortex IPC communication failed: {exc}"
