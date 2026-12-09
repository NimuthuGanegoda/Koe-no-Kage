# Contributing to Koe-no-Kage

This is a focused, modular project — keep contributions clean, scoped, and well-tested.

## Local Setup

See [README.md](README.md) for installation, provider credentials, voice reference setup, and hardware acceleration details.

## Running Checks

Backend linting and unit tests (no GPU, models, or API keys required):

```bash
pip install flake8 pytest pillow pyyaml requests
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics --exclude=client
pytest tests/
```

Web client type-checking and production build:

```bash
cd client
nvm use          # Node 20+ required (see client/.nvmrc)
npm install
npx tsc --noEmit
npm run build
```

## Guidelines

- Run both backend and client checks before opening a PR.
- Wire new features end-to-end or clearly document optional external services (such as GPT-SoVITS).
- Preserve strict security boundaries: keep the `ALLOWED_APPS` / `shell=False` allowlist in `backend/managers/action_manager.py`, untrusted-data framing in `backend/managers/fact_manager.py`, JPEG validation in `backend/core/vision_manager.py`, and server-side-only provider credentials.
