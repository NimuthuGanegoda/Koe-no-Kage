# Connecting Model Providers

Koe-no-Kage supports Google Gemini, OpenAI, Anthropic Claude, Ollama, official provider CLI accounts, and local GGUF/OpenVINO models.

## Consumer Subscriptions vs. API Access

- A consumer ChatGPT subscription does not automatically grant OpenAI API billing; generate an API key at `platform.openai.com` for direct `openai` API calls.
- For Anthropic direct API calls (`anthropic`), use an API key from the Anthropic Console.
- For Google Gemini (`gemini`), use either `GEMINI_API_KEY` or local Google Application Default Credentials (ADC).

Koe-no-Kage never requests account passwords and never scrapes browser session cookies.

## API Key Configuration

Copy `.env.example` to `.env` (or export variables in your shell):

```dotenv
OPENAI_API_KEY=...
ANTHROPIC_API_KEY=...
GEMINI_API_KEY=...
```

Environment variables always take precedence over placeholder values in `configs/character_config.yaml`. Restart the backend after updating credentials, and never commit `.env`.

Select `gemini`, `openai`, or `anthropic` in Koe-no-Kage's provider selector.

## Browser Login via Official CLIs (Local Machines)

Use the bundled launcher to run each vendor's official browser sign-in flow:

```bash
python3 scripts/connect_account.py google
python3 scripts/connect_account.py chatgpt
python3 scripts/connect_account.py claude
```

Then select `google_account`, `chatgpt_account`, or `claude_account` in the UI.

Prerequisites:
- **Google:** Google Cloud CLI (`gcloud auth application-default login`)
- **ChatGPT:** OpenAI Codex CLI (`npm install -g @openai/codex`, runs `codex login`)
- **Claude:** Claude Code (`claude auth login`)

The backend must run as the same OS user that signed in. For remote or Docker hosts, use API keys or a narrowly scoped service account instead of interactive browser logins.

## Local & Offline Models (Ollama)

Install Ollama, pull a model, and select `ollama` — no cloud keys required:

```bash
ollama pull llama3
```

## Security

Provider keys stay strictly server-side and are never returned by `/settings`. Whenever exposing Koe-no-Kage beyond localhost, set `KAGE_API_KEY` as a separate access secret.
