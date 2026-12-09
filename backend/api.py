"""FastAPI HTTP and OpenAI-compatible server for Koe-no-Kage."""

from __future__ import annotations

import json
import logging
import os
import sys
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.audio_upload import audio_file_suffix
from core.kage_engine import KageEngine
from core.vision_manager import is_jpeg_base64
from providers.tts.voice_synth import synthesize_speech
from providers.vrm.vrm_controller import VRMController

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BRAND_NAME = "Koe-no-Kage"
API_VERSION = "2.0.0"

vrm = VRMController()
is_interrupted = False
engine: KageEngine | None = None

VISION_CAPABLE_PROVIDERS = {"openai", "gemini", "anthropic", "google_account"}

ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "KAGE_ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

# Optional shared-secret auth. Leave unset for zero-config localhost use,
# and set KAGE_API_KEY whenever exposing this server beyond loopback.
API_KEY = os.environ.get("KAGE_API_KEY")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global engine
    try:
        config_path = Path(__file__).resolve().parent.parent / "configs" / "character_config.yaml"
        engine = KageEngine(config_path=config_path)
        logger.info("KageEngine initialized for %s API.", BRAND_NAME)
    except Exception as exc:
        logger.error("Failed to initialize KageEngine: %s", exc)
    yield
    if engine is not None:
        engine.close()


app = FastAPI(title=f"{BRAND_NAME} API", version=API_VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    # Local web/AIRI dev servers may pick an arbitrary localhost port.
    # Remote origins must be listed explicitly in KAGE_ALLOWED_ORIGINS.
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def require_api_key(request, call_next):
    if API_KEY and request.url.path not in ("/docs", "/openapi.json", "/health"):
        bearer = request.headers.get("authorization", "")
        bearer_key = bearer[7:] if bearer.lower().startswith("bearer ") else None
        if request.headers.get("x-api-key") != API_KEY and bearer_key != API_KEY:
            return JSONResponse(status_code=401, content={"detail": "Unauthorized"})
    return await call_next(request)


class ChatRequest(BaseModel):
    text: str
    history: list[dict] | None = None
    use_vision: bool | None = False
    image_b64: str | None = Field(default=None, max_length=4_000_000)


class ModelSettings(BaseModel):
    provider: str
    model: str | None = None


class OpenAIChatRequest(BaseModel):
    """Subset of the OpenAI chat schema used by external frontends such as AIRI."""

    model: str = "kage"
    messages: list[dict]
    stream: bool = False
    temperature: float | None = None
    max_tokens: int | None = None


def unavailable_response() -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "detail": (
                "KageEngine is not initialized. "
                "Check the server logs and provider configuration."
            )
        },
    )


@app.get("/health")
async def health():
    return JSONResponse(
        status_code=200 if engine is not None else 503,
        content={
            "status": "ok" if engine is not None else "unavailable",
            "service": BRAND_NAME,
            "version": API_VERSION,
        },
    )


@app.get("/v1/models")
async def openai_models():
    """Expose Koe-no-Kage as an OpenAI-compatible provider for external clients."""
    if engine is None:
        return unavailable_response()
    model = str(engine.real_llm_path or "kage")
    return {
        "object": "list",
        "data": [{"id": model, "object": "model", "owned_by": "koe-no-kage"}],
    }


@app.post("/v1/chat/completions")
async def openai_chat_completions(request: OpenAIChatRequest):
    if engine is None:
        return unavailable_response()

    messages = [m for m in request.messages if m.get("role") in {"system", "user", "assistant"}]
    user_indices = [i for i, m in enumerate(messages) if m.get("role") == "user"]
    if not user_indices:
        return JSONResponse(
            status_code=400,
            content={"error": {"message": "A user message is required"}},
        )

    last_user = user_indices[-1]
    content = messages[last_user].get("content", "")
    image_b64 = None

    if isinstance(content, list):
        image_parts = [
            part
            for part in content
            if isinstance(part, dict) and part.get("type") == "image_url"
        ]
        if len(image_parts) > 1:
            return JSONResponse(
                status_code=400,
                content={"error": {"message": "Only one inline JPEG image is supported per message"}},
            )
        if image_parts:
            image_data = image_parts[0].get("image_url")
            image_url = image_data.get("url") if isinstance(image_data, dict) else None
            prefix = "data:image/jpeg;base64,"
            if not isinstance(image_url, str) or not image_url.startswith(prefix):
                return JSONResponse(
                    status_code=400,
                    content={"error": {"message": "Images must be inline JPEG data URLs"}},
                )
            image_b64 = image_url[len(prefix) :]
            if not is_jpeg_base64(image_b64):
                return JSONResponse(
                    status_code=400,
                    content={"error": {"message": "The inline JPEG image is invalid or too large"}},
                )
        content = "\n".join(
            str(part.get("text", ""))
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )

    if image_b64 and engine.llm_provider not in VISION_CAPABLE_PROVIDERS:
        return JSONResponse(
            status_code=400,
            content={
                "error": {
                    "message": (
                        f"Screen images are not supported by the {engine.llm_provider} provider"
                    )
                }
            },
        )

    history = messages[:last_user]
    try:
        text, _ = engine.chat(str(content), history=history, image_b64=image_b64)
    except Exception as exc:
        logger.exception("OpenAI-compatible chat failed")
        return JSONResponse(status_code=500, content={"error": {"message": str(exc)}})

    completion_id = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())
    model = request.model or str(engine.real_llm_path or "kage")

    if request.stream:

        def events():
            chunk = {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "delta": {"role": "assistant", "content": text},
                        "finish_reason": None,
                    }
                ],
            }
            yield f"data: {json.dumps(chunk)}\n\n"
            chunk["choices"] = [{"index": 0, "delta": {}, "finish_reason": "stop"}]
            yield f"data: {json.dumps(chunk)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(events(), media_type="text/event-stream")

    return {
        "id": completion_id,
        "object": "chat.completion",
        "created": created,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


@app.get("/settings")
async def get_settings():
    if engine is None:
        return unavailable_response()
    return {
        "brand": BRAND_NAME,
        "companion_name": engine.companion_name,
        "provider": engine.llm_provider,
        "model": engine.real_llm_path,
        "available_providers": [
            "neocortex",
            "google_account",
            "chatgpt_account",
            "claude_account",
            "gemini",
            "openai",
            "anthropic",
            "ollama",
            "openvino",
            "cpu_legacy",
            "llama_cpp",
        ],
        "supports_vision": engine.llm_provider in VISION_CAPABLE_PROVIDERS,
        "asr_enabled": engine.asr is not None,
        "local_actions_enabled": engine.local_actions_enabled,
    }


@app.post("/settings")
async def update_settings(settings: ModelSettings):
    if engine is None:
        return unavailable_response()
    try:
        msg = engine.switch_model(settings.provider, settings.model)
        return {
            "message": msg,
            "provider": engine.llm_provider,
            "model": engine.real_llm_path,
            "supports_vision": engine.llm_provider in VISION_CAPABLE_PROVIDERS,
        }
    except Exception as exc:
        logger.error("Failed to switch model: %s", exc)
        return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.post("/interrupt")
async def interrupt_endpoint():
    global is_interrupted
    is_interrupted = True
    logger.info("Interruption signal received.")
    return {"status": "ok", "message": "Stopping generation/playback"}


@app.post("/chat")
async def chat_endpoint(request: ChatRequest):
    global is_interrupted
    if engine is None:
        return unavailable_response()
    if request.image_b64:
        if engine.llm_provider not in VISION_CAPABLE_PROVIDERS:
            return JSONResponse(
                status_code=400,
                content={
                    "detail": (
                        f"Screen images are not supported by the {engine.llm_provider} provider."
                    )
                },
            )
        if not is_jpeg_base64(request.image_b64):
            return JSONResponse(
                status_code=400,
                content={"detail": "Screen image must be a valid JPEG under 4 MB."},
            )
    is_interrupted = False
    try:
        response_text, updated_history = engine.chat(
            request.text,
            history=request.history,
            use_vision=bool(request.use_vision),
            image_b64=request.image_b64,
        )

        if is_interrupted:
            return JSONResponse(status_code=204, content={"message": "Interrupted"})

        vrm_state = vrm.update_vrm_state(response_text)

        uid = uuid.uuid4().hex
        audio_filename = f"kage_output_{uid}.wav"
        audio_path = Path("audio") / audio_filename
        audio_path.parent.mkdir(parents=True, exist_ok=True)

        audio_url = None
        try:
            gen_path = synthesize_speech(response_text, audio_path)
            if gen_path:
                audio_url = f"/audio/{audio_filename}"
        except Exception as exc:
            logger.error("Voice synthesis failed: %s", exc)

        return {
            "text": response_text,
            "history": updated_history,
            "audio_url": audio_url,
            "vrm_state": vrm_state,
        }
    except Exception as exc:
        logger.error("Chat failed: %s", exc)
        return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.post("/voice")
async def voice_endpoint(
    file: UploadFile = File(...),
    history: str | None = Form(None),
    use_vision: bool = Form(False),
):
    global is_interrupted
    if engine is None:
        return unavailable_response()
    is_interrupted = False
    if engine.asr is None:
        return JSONResponse(
            status_code=501,
            content={
                "detail": (
                    "Server-side speech recognition is disabled on this deployment. "
                    "Use browser speech recognition instead."
                )
            },
        )
    audio_suffix = audio_file_suffix(file.content_type, file.filename)
    if audio_suffix is None:
        return JSONResponse(
            status_code=415,
            content={"detail": "Unsupported audio recording format."},
        )

    temp_audio = Path("audio") / f"temp_upload_{uuid.uuid4().hex}{audio_suffix}"
    try:
        temp_audio.parent.mkdir(parents=True, exist_ok=True)
        with open(temp_audio, "wb") as buffer:
            buffer.write(await file.read())

        user_text = engine.asr.transcribe(str(temp_audio))
        if not user_text:
            return JSONResponse(status_code=400, content={"detail": "Could not hear anything."})

        history_list = json.loads(history) if history else None
        response_text, updated_history = engine.chat(
            user_text,
            history=history_list,
            use_vision=use_vision,
        )

        if is_interrupted:
            return JSONResponse(status_code=204, content={"message": "Interrupted"})

        vrm_state = vrm.update_vrm_state(response_text)

        uid = uuid.uuid4().hex
        audio_filename = f"kage_output_{uid}.wav"
        audio_path = Path("audio") / audio_filename

        audio_url = None
        try:
            gen_path = synthesize_speech(response_text, audio_path)
            if gen_path:
                audio_url = f"/audio/{audio_filename}"
        except Exception as exc:
            logger.error("Voice synthesis failed: %s", exc)

        return {
            "user_text": user_text,
            "text": response_text,
            "history": updated_history,
            "audio_url": audio_url,
            "vrm_state": vrm_state,
        }
    except Exception as exc:
        logger.error("Voice chat failed: %s", exc)
        return JSONResponse(status_code=500, content={"detail": str(exc)})
    finally:
        temp_audio.unlink(missing_ok=True)


@app.get("/audio/{filename}")
async def get_audio(filename: str):
    audio_dir = Path("audio").resolve()
    safe_name = Path(filename).name
    path = (audio_dir / safe_name).resolve()
    if path.parent != audio_dir or not path.exists():
        return JSONResponse(status_code=404, content={"detail": "Audio not found"})
    return FileResponse(path)


if __name__ == "__main__":
    import uvicorn

    # Default to loopback only; set KAGE_HOST=0.0.0.0 explicitly to expose on
    # the LAN, and set KAGE_API_KEY whenever exposing beyond localhost.
    host = os.environ.get("KAGE_HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host=host, port=port)
