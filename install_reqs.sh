#!/usr/bin/env bash
set -euo pipefail

# Adjust the PyTorch wheel index (cu126 / cu128 / cpu) to match your CUDA toolkit (`nvidia-smi`).
pip install uv
pip install torch==2.6.0 torchaudio --index-url https://download.pytorch.org/whl/cu126
uv pip install -r requirements/extra-req.txt --no-deps
uv pip install -r requirements/requirements.txt
uv pip install google-auth google-auth-oauthlib

echo "--------------------------------------------------------"
echo "Koe-no-Kage: Optional Google Application Default Login"
echo "Opening your browser to connect Google ADC credentials."
echo "--------------------------------------------------------"
gcloud auth application-default login || echo "Note: gcloud CLI not found. Install it for browser login, or configure API keys via environment variables."

python3 - <<'PYCODE'
import nltk
for pkg in ["averaged_perceptron_tagger", "cmudict"]:
    nltk.download(pkg)
PYCODE
