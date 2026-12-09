# 声の影 — Koe-no-Kage

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-222230.svg?logo=python&logoColor=e04f7b)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-d6b26e.svg)](LICENSE)
[![Multi-LLM](https://img.shields.io/badge/Models-Gemini%20%7C%20OpenAI%20%7C%20Claude%20%7C%20Ollama%20%7C%20Local-e04f7b)](https://github.com/NimuthuGanegoda/Koe-no-Kage)
[![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20Windows%20%7C%20macOS%20%7C%20PWA-1e1e2c)](https://github.com/NimuthuGanegoda/Koe-no-Kage)

**Koe-no-Kage** (*声の影* — *Shadow of Voice*) is the integrated unprivileged voice, vision, and 3D VRM companion stage for **NeoCortex**, featuring **Yae Miko** (`Miko`) as its default persona.

> **NeoCortex Trust Boundary:** Inside NeoCortex (`companion/`), Koe-no-Kage defaults to the native `neocortex` `AF_UNIX` IPC provider (`neocortex-core`) with `local_actions_enabled: false`. All OS actions remain strictly capability-gated through `neocortex-core` → `neocortex-tool-broker` → policy and user approval, and a missing `neocortex-core` socket fails closed without silent cloud failover.

It pairs multi-provider LLM orchestration, persistent vector memory, autonomous user-fact profiling, screen vision, expressive 3D VRM rendering, and optional GPT-SoVITS voice synthesis behind both a bespoke React PWA and an OpenAI-compatible API.

---

## Architecture

```text
Web Stage (React + Vite + Three.js VRM)  ──or──  External Client (AIRI / OpenAI API)
                        │
                        ▼
        FastAPI Server (backend/api.py)  [KAGE_API_KEY / CORS]
                        │
                        ▼
          KageEngine (backend/core/kage_engine.py)
            ├── Multi-LLM Router (Gemini, OpenAI, Claude, Ollama, GGUF, OpenVINO, CLI)
            ├── ChromaDB Vector Memory & Untrusted-Framed Fact Profile
            ├── VisionManager (Client screen-share JPEG / optional host capture)
            ├── Allowlisted ActionManager (open_website, get_time, launch_app)
            ├── ASR Pipeline (Faster-Whisper, Whisper.cpp, OpenVINO, Browser Speech)
            └── VoiceSynthesizer (External GPT-SoVITS HTTP backend) + VRMController
```

### Repository Layout

- **`backend/`**: `KageEngine` orchestrator, FastAPI + OpenAI-compatible API, hardware detector, managers (memory, facts, actions, models), and pluggable ASR/LLM/TTS/VRM providers.
- **`client/`**: Dark-shrine React + TypeScript PWA with Three.js VRM avatar rendering, real-time lip-sync analyser, screen-share capture, push-to-talk audio, and runtime provider switching.
- **`configs/`**: Persona presets and runtime settings ([character_config.yaml](configs/character_config.yaml) and [lite_config.yaml](configs/lite_config.yaml)).
- **`character_files/`**: Drop-in folder for your custom voice reference WAV clip (see [character_files/README.md](character_files/README.md)).
- **`docs/`**: Guides for VPS deployment, Render free-tier deployment, AIRI integration, model provider auth, Windows setup, and Lite Mode.
- **`requirements/`**: Core, extra, legacy CPU, and Lite Mode Python dependency manifests.
- **`scripts/`**: Account OAuth helper, OpenVINO model converter, and Lite Mode launchers.

---

## Key Capabilities

| Capability | Details |
| :--- | :--- |
| **Default Persona** | Ships with **Yae Miko (`Miko`)** and wake word `"miko"`, fully customizable in `configs/character_config.yaml`. |
| **Multi-Brain Routing** | Hot-swap between **Gemini**, **OpenAI**, **Anthropic Claude**, **Ollama**, **Google/ChatGPT/Claude CLI accounts**, **llama.cpp (GGUF)**, and **OpenVINO** live from the UI. |
| **Persistent Memory & Facts** | **ChromaDB** semantic recall plus schema-constrained, untrusted-framed user fact extraction. |
| **Screen Vision** | Share a screen or window from the web stage; a single resized JPEG frame is attached only to your next message. |
| **Voice I/O & Lip-Sync** | Hold-to-speak microphone capture (server ASR or browser Web Speech fallback), continuous VAD + wake word in terminal mode, optional **GPT-SoVITS** synthesis, and **Three.js VRM** blendshape lip-sync. |
| **Allowlisted Actions** | Safe desktop actions (`open_website`, `get_time`, `launch_app` with strict app allowlist and `shell=False`). |
| **Hardware Auto-Tuning** | Automatically routes across **NVIDIA CUDA**, **Apple Silicon Metal (MPS)**, **AMD ROCm**, **Intel NPU (OpenVINO)**, and CPU-only hosts. |
| **OpenAI-Compatible API** | Exposes `/v1/models` and `/v1/chat/completions` (JSON + SSE streaming) for [Project AIRI](docs/AIRI_INTEGRATION.md) or custom clients. |

---

## Quick Start

### Prerequisites

1. **Python 3.10+**
2. **Node.js 20+** (for building or developing the web stage in `client/`)
3. **FFmpeg** (required for audio/voice pipelines)
4. **Git**

### Install

**Lightweight NeoCortex Bridge (Recommended inside NeoCortex — no PyTorch/ChromaDB required):**
```bash
python3 -m venv companion/.venv
companion/.venv/bin/pip install -r companion/requirements/bridge.txt
./tools/launch_companion.sh
```

**Full Standalone Local ML Stack (Linux / macOS):**
```bash
git clone https://github.com/NimuthuGanegoda/Koe-no-Kage.git
cd Koe-no-Kage
chmod +x install_reqs.sh run_web.sh
./install_reqs.sh
```

**Windows:**
```cmd
git clone https://github.com/NimuthuGanegoda/Koe-no-Kage.git
cd Koe-no-Kage
install_reqs.bat
```
See [docs/WINDOWS_GUIDE.md](docs/WINDOWS_GUIDE.md) for Windows-specific notes.

### Configure Providers & Voice

1. Copy `.env.example` to `.env` (or export environment variables directly) and add your preferred provider key (`GEMINI_API_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY`), or authenticate an official CLI account with `python3 scripts/connect_account.py <google|chatgpt|claude>`. See [docs/MODEL_ACCOUNTS.md](docs/MODEL_ACCOUNTS.md).
2. Customize persona prompts, wake word, and defaults in `configs/character_config.yaml`.
3. *(Optional)* For voice synthesis, place a 3–10 second WAV clip in `character_files/voice_reference.wav` and set `tts_config.ref_audio_path` in `configs/character_config.yaml` (details in [character_files/README.md](character_files/README.md)). Without a reference clip or running GPT-SoVITS server, Koe-no-Kage runs cleanly in text mode.
4. *(Optional)* For a custom 3D avatar, place a `.vrm` model at `client/public/models/miko.vrm` (or set `VITE_VRM_MODEL_URL`). When absent, the bespoke SVG kitsune crest renders automatically.

---

## Running Koe-no-Kage

### Web Stage & API (Recommended)

Terminal 1 — Backend API (`http://127.0.0.1:8000`):
```bash
./run_web.sh            # Linux / macOS
# or: python3 main.py --web
# or on Windows: run_web.bat
```

Terminal 2 — Web Client (`http://localhost:5173`):
```bash
cd client
npm install
npm run dev
```

### Terminal Modes

```bash
python3 main.py --chat         # Voice + continuous VAD / wake-word mode
python3 main.py --chat --ptt   # Voice with push-to-talk (Enter to start/stop)
python3 main.py --text         # Keyboard-only terminal chat
```

For minimal-resource machines, see [docs/LITE_MODE.md](docs/LITE_MODE.md) (`python3 scripts/lite_chat.py`).

---

## Deployment & Integrations

- **Self-Hosted VPS + HTTPS (Docker & Caddy):** [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)
- **Free Tier on Render:** [docs/DEPLOYMENT_FREE.md](docs/DEPLOYMENT_FREE.md)
- **Project AIRI OpenAI-Compatible Bridge:** [docs/AIRI_INTEGRATION.md](docs/AIRI_INTEGRATION.md)
- **Connecting Model Providers:** [docs/MODEL_ACCOUNTS.md](docs/MODEL_ACCOUNTS.md)
- **Lite Mode (Low-End Hardware):** [docs/LITE_MODE.md](docs/LITE_MODE.md)

---

## Development & Tests

```bash
pip install flake8 pytest pillow pyyaml requests
pytest tests/

cd client
npx tsc --noEmit
npm run build
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

---

## Credits & License

Built with **FastAPI**, **React**, **Three.js / `@pixiv/three-vrm`**, **ChromaDB**, **Faster-Whisper**, **GPT-SoVITS**, and open model ecosystems. Interruption and VRM patterns are informed by **AIRI** and **Open-LLM-VTuber**; autonomous fact extraction is inspired by **Mem0**.

Distributed under the **MIT License** — see [LICENSE](LICENSE) for full copyright and permission notices.
