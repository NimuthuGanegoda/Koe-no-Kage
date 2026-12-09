# Koe-no-Kage Lite Mode (Low-Resource Hardware)

Lite Mode runs Koe-no-Kage with minimal CPU and memory overhead on older laptops, thin clients, or CPU-only machines without a dedicated GPU.

## What Lite Mode Changes

- **Text-first runtime:** Skips heavy local Whisper/PyTorch/ChromaDB initialization.
- **Cloud-offloaded inference:** Defaults to lightweight cloud models (`gemini-2.5-flash` or `gpt-4.1-mini`) configured in `configs/lite_config.yaml`.
- **Minimal dependencies:** Installs only the slim dependency set in `requirements/lite_requirements.txt`.
- **Hardware auto-routing:** When you do run the full stack, `HardwareDetector` automatically targets Intel NPU (OpenVINO), Apple Silicon (Metal), AMD ROCm, or legacy CPU fallback.

## Quick Start

```bash
./scripts/install_lite.sh
./scripts/run_lite.sh
```

Or launch text-only Lite Mode directly:

```bash
python3 scripts/lite_chat.py
```

## Configuration

Edit `configs/lite_config.yaml` (or export `GEMINI_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`) to choose your provider, model, and persona prompt. History is stored locally in `chat_history_lite.json`.

### Apple Silicon Metal Tip (Full Stack)

If compiling `llama-cpp-python` on Apple Silicon (M1/M2/M3/M4), enable Metal acceleration:

```bash
CMAKE_ARGS="-DGGML_METAL=on" pip install llama-cpp-python --force-reinstall --no-cache-dir
```
