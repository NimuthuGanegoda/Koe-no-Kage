# AIRI + Koe-no-Kage Integration

Koe-no-Kage can pair with [Project AIRI](https://github.com/moeru-ai/airi) as an external VRM/Live2D stage while keeping Koe-no-Kage's Python model routing, Yae Miko persona, ChromaDB memory, user-fact profiling, allowlisted actions, and vision backend.

This is an API-level bridge rather than a vendored source copy, keeping Koe-no-Kage's React PWA and AIRI's Vue/pnpm workspace cleanly decoupled.

## Architecture

```text
AIRI Stage (VRM/Live2D, voice, UI)
              |
              | OpenAI-compatible HTTP API
              v
Koe-no-Kage FastAPI (/v1/chat/completions, /v1/models)
              |
              +-- Persona & conversation history
              +-- ChromaDB memory & fact extraction
              +-- Allowlisted actions & screen vision
              +-- Active local/cloud LLM provider
```

## Quick Start

1. Start Koe-no-Kage's backend:

   ```bash
   ./run_web.sh
   ```

   The API listens on `http://127.0.0.1:8000` by default.

2. Clone and run AIRI separately following AIRI's documentation:

   ```bash
   git clone https://github.com/moeru-ai/airi.git
   cd airi
   pnpm install
   pnpm dev
   ```

3. In AIRI's provider settings, choose **OpenAI Compatible** and configure:

   - **Base URL:** `http://127.0.0.1:8000/v1`
   - **API key:** any non-empty string when `KAGE_API_KEY` is unset (or the exact `KAGE_API_KEY` value when auth is enabled — accepted as a Bearer token)
   - **Model:** the ID returned by `GET http://127.0.0.1:8000/v1/models`

## Remote or Container Deployments

Set `KAGE_ALLOWED_ORIGINS` to AIRI's public origin, serve both services over HTTPS, and always set `KAGE_API_KEY` before exposing Koe-no-Kage beyond localhost.

## Supported Compatibility Endpoints

- `GET /health`
- `GET /v1/models`
- `POST /v1/chat/completions` (standard JSON and SSE streaming, plain text and structured multimodal text/JPEG blocks)

AIRI handles its own avatar rendering and speech pipeline. Koe-no-Kage's native `/chat`, `/voice`, `/audio`, `/interrupt`, and `/settings` endpoints remain available for the bundled React stage.

## Attribution

Project AIRI is copyright its contributors and distributed under the MIT License. No AIRI source code is vendored in Koe-no-Kage.
