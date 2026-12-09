# Pinned to bookworm (not the floating `slim` tag) specifically: `slim`
# currently resolves to trixie's GCC 14, which has a libstdc++ regression
# that breaks llama-cpp-python's vendored cpp-httplib build. bookworm's
# GCC 12 builds cleanly.
FROM python:3.10-slim-bookworm

# ffmpeg: audio/voice conversion.
# libsndfile1: required by `soundfile`.
# libportaudio2: required by `sounddevice` imports even in headless containers.
# build-essential, cmake, git: native extension toolchains (pyopenjtalk, ctranslate2, llama-cpp-python).
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg libsndfile1 libportaudio2 build-essential cmake git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements/ requirements/

RUN pip install --no-cache-dir uv

# CPU-only torch by default for portable server builds. For NVIDIA GPU hosts
# with nvidia-container-toolkit, swap to the CUDA wheel index in install_reqs.sh.
RUN uv pip install --system torch torchaudio --index-url https://download.pytorch.org/whl/cpu
RUN uv pip install --system -r requirements/extra-req.txt --no-deps
RUN uv pip install --system -r requirements/requirements.txt

# Install legacy CPU ASR/LLM packages as well so hardware auto-detection
# works cleanly on cloud CPUs without AVX2 (where KageEngine falls back to cpu_legacy).
RUN uv pip install --system -r requirements/requirements_legacy.txt

# Runtime provider & memory packages referenced by KageEngine.
RUN uv pip install --system chromadb ollama google-generativeai pyperclip \
    google-auth google-auth-oauthlib

COPY backend/ backend/
COPY main.py .

# configs/ and character_files/ are mounted at runtime (see docker-compose.yml)
# so secrets and personal voice assets are never baked into an image layer.

ENV KAGE_HOST=0.0.0.0
WORKDIR /app/backend
EXPOSE 8000
CMD ["python3", "api.py"]
