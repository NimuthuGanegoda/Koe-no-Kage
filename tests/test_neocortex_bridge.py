import json
import struct
from unittest.mock import MagicMock, patch

from backend.core import hardware as hardware_mod
from backend.core import kage_engine as kage_engine_mod
from backend.core.kage_engine import KageEngine
from backend.managers import memory_manager as memory_mod
from backend.providers.llm.credentials import provider_api_key
from backend.providers.llm.llm_neocortex import NeoCortexLLM


def _pack_frame(kind: str, body: dict, request_id: str = "req-1") -> bytes:
    payload = json.dumps(
        {
            "protocol": 1,
            "request_id": request_id,
            "kind": kind,
            "body": body,
        }
    ).encode("utf-8")
    return struct.pack(">I", len(payload)) + payload


def test_neocortex_provider_fails_closed_when_socket_missing(tmp_path):
    provider = NeoCortexLLM(socket_path=tmp_path / "missing.sock")
    reply = provider.generate([{"role": "user", "content": "check system status"}])

    assert "neocortex-core is not running" in reply


def test_neocortex_provider_never_receives_cloud_credentials(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-secret")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "ant-secret")

    assert provider_api_key("neocortex", {"OPENAI_API_KEY": "sk-config"}) is None


@patch("backend.providers.llm.llm_neocortex.socket.socket")
def test_neocortex_af_unix_protocol_exchange_and_tool_report(mock_socket_cls, tmp_path):
    fake_sock_path = tmp_path / "core.sock"
    fake_sock_path.write_text("", encoding="utf-8")

    mock_sock = MagicMock()
    mock_socket_cls.return_value = mock_sock

    sent_frames = []

    def capture_sendall(data: bytes):
        length = struct.unpack(">I", data[:4])[0]
        sent_frames.append(json.loads(data[4 : 4 + length].decode("utf-8")))

    mock_sock.sendall.side_effect = capture_sendall

    incoming = (
        _pack_frame(
            "hello.ok",
            {
                "component": "neocortex-core",
                "version": "0.1.0",
                "session": 1,
                "max_frame": 1048576,
            },
            "req-1",
        )
        + _pack_frame("assistant.delta", {"text": "Checking NeOS health. "}, "req-2")
        + _pack_frame(
            "action.result",
            {"tool": "system.info", "result": {"output": "Linux x86_64"}},
            "req-2",
        )
        + _pack_frame("assistant.done", {"stop": "complete"}, "req-2")
    )

    cursor = {"pos": 0}

    def fake_recv(n: int) -> bytes:
        pos = cursor["pos"]
        chunk = incoming[pos : pos + n]
        cursor["pos"] = pos + len(chunk)
        return chunk

    mock_sock.recv.side_effect = fake_recv

    provider = NeoCortexLLM(socket_path=fake_sock_path)
    output = provider.generate([{"role": "user", "content": "inspect system"}])

    assert "Checking NeOS health." in output
    assert "[system.info]: Linux x86_64" in output
    assert len(sent_frames) == 2
    assert sent_frames[0]["kind"] == "hello"
    assert sent_frames[0]["body"] == {"component": "koe-no-kage", "version": "2.0.0"}
    assert sent_frames[1]["kind"] == "user.message"
    assert sent_frames[1]["body"] == {"text": "inspect system"}


@patch("backend.providers.llm.llm_neocortex.socket.socket")
def test_neocortex_rejects_oversized_frame_before_reading_payload(mock_socket_cls, tmp_path):
    fake_sock_path = tmp_path / "core.sock"
    fake_sock_path.write_text("", encoding="utf-8")

    mock_sock = MagicMock()
    mock_socket_cls.return_value = mock_sock

    # Announce a 10 MiB frame (> 1 MiB cap) with no payload following.
    oversized_header = struct.pack(">I", 10 * 1024 * 1024)
    mock_sock.recv.side_effect = [oversized_header]

    provider = NeoCortexLLM(socket_path=fake_sock_path)
    result = provider.generate([{"role": "user", "content": "hello"}])

    assert "invalid NeoCortex IPC frame length" in result
    assert mock_sock.recv.call_count == 1


def test_hardware_detector_works_without_torch_or_cpuinfo(monkeypatch):
    monkeypatch.setattr(hardware_mod, "torch", None)
    monkeypatch.setattr(hardware_mod, "cpuinfo", None)

    detector = hardware_mod.HardwareDetector()
    cfg = detector.get_hardware_config()

    assert cfg["torch_available"] is False
    assert cfg["backend"] in {"openvino", "cpu_modern", "cpu_legacy", "cpu"}


def test_memory_manager_falls_back_cleanly_without_chromadb(monkeypatch, tmp_path):
    monkeypatch.setattr(memory_mod, "chromadb", None)

    memory = memory_mod.MemoryManager(db_path=str(tmp_path / "chroma"))
    assert memory.persistent is False

    memory.add_memory("Arch Linux runs NeOS cleanly", role="user")
    recalled = memory.get_context("Tell me about NeOS on Arch")
    assert "NeOS" in recalled


def test_kage_engine_neocortex_mode_disables_local_actions_and_stray_fact_calls(monkeypatch, tmp_path):
    cfg_file = tmp_path / "character_config.yaml"
    cfg_file.write_text(
        "\n".join(
            [
                'companion_name: "Miko"',
                'llm_provider: "neocortex"',
                'model: "neocortex-core"',
                "local_actions_enabled: false",
                "asr_enabled: true",
                "presets:",
                "  default:",
                '    system_prompt: "You are Miko."',
            ]
        ),
        encoding="utf-8",
    )

    # Simulate missing optional ML packages (no torch, no chromadb, no local ASR).
    monkeypatch.setattr(hardware_mod, "torch", None)
    monkeypatch.setattr(memory_mod, "chromadb", None)

    def broken_asr(*_args, **_kwargs):
        raise ImportError("faster_whisper not installed")

    monkeypatch.setattr(kage_engine_mod.ASRFactory, "create_asr", broken_asr)

    calls = []

    class FakeCoreProvider:
        def generate(self, messages, image_b64=None):
            calls.append(messages)
            return 'Sure! [ACTION: {"action": "launch_app", "param": "calculator"}]'

    monkeypatch.setattr(
        kage_engine_mod.LLMFactory,
        "create_llm",
        lambda *_args, **_kwargs: FakeCoreProvider(),
    )

    engine = KageEngine(config_path=cfg_file)
    try:
        assert engine.asr is None
        assert engine.local_actions_enabled is False
        assert engine.fact_extraction_enabled is False

        with patch.object(engine.action_manager, "parse_and_execute") as mock_exec:
            reply, _ = engine.chat("open calculator")
            mock_exec.assert_not_called()

        # Exactly one LLM call — no stray background fact-extraction turn into neocortex-core.
        assert len(calls) == 1
        assert "[ACTION:" in reply
    finally:
        engine.close()
