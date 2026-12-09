# Deploying Koe-no-Kage on a VPS (Docker + Caddy)

This guide covers deploying Koe-no-Kage over HTTPS on your own domain for **single-user** access. For local development, see [README.md](../README.md).

---

## Screen Vision on Remote Deployments

The web stage supports browser screen/window sharing after explicit user permission. While sharing is active, a single resized JPEG frame is attached to your next text message (no continuous video streaming). Client screen vision works with Gemini, OpenAI, and Anthropic API providers and requires HTTPS (or localhost).

Host-side `pyautogui` capture only sees the server running the backend, so use the web client's screen-share button for remote deployments.

---

## Prerequisites

1. A domain with a DNS `A` record pointing to your server.
2. Docker and Docker Compose installed on the host.
3. *(Optional)* A running GPT-SoVITS inference server reachable from the backend container if you want synthesized voice output.

---

## 1. Configure Environment & Secrets

```bash
cp .env.example .env
```

Set:
- `KAGE_API_KEY` — generate with `openssl rand -hex 32`. Required for safe public exposure.
- `KAGE_ALLOWED_ORIGINS` — your domain (needed only if client and API are on separate origins).
- `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` — set the provider keys you use (environment variables override `configs/character_config.yaml`).
- `KAGE_TTS_URL` — optional GPT-SoVITS endpoint (see step 2).

## 2. Optional GPT-SoVITS Networking

Inside Docker, `127.0.0.1` refers to the container itself, not the host. If GPT-SoVITS runs on the same machine as Docker:

- **Host networking:** add `network_mode: host` to `backend` in `docker-compose.yml` and update `Caddyfile` to `reverse_proxy 127.0.0.1:8000`.
- **Bridge networking (recommended):** add to `backend` in `docker-compose.yml`:
  ```yaml
  extra_hosts:
    - "host.docker.internal:host-gateway"
  ```
  and set `KAGE_TTS_URL=http://host.docker.internal:9880/tts` in `.env`.

## 3. Build the Web Client

```bash
cd client
npm install
npm run build
```

`docker-compose.yml` mounts `client/dist/` directly into Caddy. Re-run `npm run build` before redeploying client updates.

## 4. Set Your Domain in `Caddyfile`

Replace `kage.example.com` in `Caddyfile` with your real domain.

## 5. Launch

```bash
docker compose up -d --build
```

Caddy provisions TLS certificates automatically once DNS resolves to your host.

## 6. Updating

```bash
git pull
cd client && npm run build && cd ..
docker compose up -d --build
```

---

## Troubleshooting

- **Endpoints return `503` after startup:** `KageEngine` initialization failed during FastAPI lifespan startup (leaving `engine = None`). Inspect `docker compose logs backend` for the underlying import or configuration error.
- **Native wheel build fails during `docker build`:** `pyopenjtalk`, `ctranslate2`, or `llama-cpp-python` compile native code; inspect build logs for any missing system library.
- **TTS fails silently (`audio_url: null`):** Verify `KAGE_TTS_URL` is reachable from inside the backend container and that `tts_config.ref_audio_path` points to a real WAV file on the GPT-SoVITS host.
