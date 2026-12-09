# Deploying Koe-no-Kage for Free on Render

Free-tier alternative to [DEPLOYMENT.md](DEPLOYMENT.md) with no VPS or custom domain required: Render hosts the backend (Docker Web Service) and web stage (Static Site) as two free services.

---

## Important Free-Tier Constraints

- **Client-side screen vision:** Use the web UI's screen-share control (one JPEG frame per message, supported on Gemini, OpenAI, and Anthropic API providers over HTTPS).
- **512 MB RAM / 0.1 CPU:** Local Whisper and local LLMs will not fit. Use a cloud provider (`gemini`, `openai`, or `anthropic`) and set `asr_enabled: false` so the UI uses browser speech recognition.
- **Idle spin-down:** Free web services sleep after 15 minutes of inactivity; the first message after sleep takes ~1 minute while the container wakes.
- **Ephemeral disk:** Runtime files (generated WAVs, `chat_history.json`) reset on redeploy or sleep.
- **Optional TTS:** Unless you point `KAGE_TTS_URL` at an external GPT-SoVITS host, voice synthesis gracefully returns `audio_url: null` and chat continues in text mode.

---

## Architecture on Render

| Service | Type | Source |
| :--- | :--- | :--- |
| Backend | Web Service (Docker) | repo root `Dockerfile` |
| Client | Static Site | `client/` (Vite build) |

They communicate over CORS (`KAGE_ALLOWED_ORIGINS` on backend, `VITE_API_BASE` baked into the client at build time).

---

## 1. Configure Secrets & Config

`Dockerfile` does not bake `configs/` into the image so credentials never enter image layers.

1. Set your cloud API key(s) (`GEMINI_API_KEY`, `OPENAI_API_KEY`, or `ANTHROPIC_API_KEY`) as Render Environment Variables on the backend service.
2. Add a Render **Secret File** at `/app/configs/character_config.yaml` based on `configs/character_config.yaml` with `asr_enabled: false` (and your preferred `companion_name` / `llm_provider`).

## 2. Create the Backend Web Service

New → Web Service → connect `NimuthuGanegoda/Koe-no-Kage` → Runtime: **Docker**.

Environment variables:
- `KAGE_ALLOWED_ORIGINS` — set to your Static Site URL after step 3 (e.g. `https://koe-no-kage.onrender.com`).
- `KAGE_API_KEY` — generate with `openssl rand -hex 32`.
- `KAGE_TTS_URL` — optional external GPT-SoVITS URL.

`KAGE_HOST=0.0.0.0` (from `Dockerfile`) and Render's `$PORT` are handled automatically.

## 3. Create the Client Static Site

New → Static Site → same repo:

- **Root directory:** `client`
- **Build command:** `npm install && npm run build`
- **Publish directory:** `dist`
- **Environment variable:** `VITE_API_BASE` = your backend service URL (build-time variable; changing it requires rebuilding the static site).

Once deployed, set `KAGE_ALLOWED_ORIGINS` on the backend service to the Static Site URL and redeploy.

## 4. Troubleshooting

- **CORS errors:** Confirm `KAGE_ALLOWED_ORIGINS` exactly matches the Static Site origin (no trailing slash) and redeploy the backend.
- **`503` responses:** Inspect backend logs for the `KageEngine` startup error — usually a missing `/app/configs/character_config.yaml` Secret File or invalid API credentials.
