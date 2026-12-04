"""HTTP API for text-to-speech: the voicebot reads its answers aloud with Qwen3-TTS.

Run from src/tts (reads .env at the repo root):
    uv run uvicorn api:app --port 8002

    curl -F language=de -F text="Der Selbstbehalt ist auf 700 Franken pro Jahr begrenzt." \
        http://localhost:8002/speak --output test.wav

TTS_BACKEND chooses where Qwen3-TTS runs, behind the same interface:
"hf_endpoint" (default, your own Hugging Face Inference Endpoint),
"hf_provider" (serverless through Together, no clone), "hf_space" (the public
Qwen/Qwen3-TTS Space) or "local" (this machine). README.md compares them.

The frontend fetches the audio here, separately from /ask: when this service
is down or not configured, the chat still works, only reading aloud does not.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

import hf_endpoint_tts  # noqa: E402
import hf_provider_tts  # noqa: E402
import hf_space_tts  # noqa: E402
import local_tts  # noqa: E402
import text_prep  # noqa: E402
from common import TTSError, WarmingUp, change_speed, speed_from_env, voice_from_env, wav_seconds  # noqa: E402

MAX_TEXT_CHARS = 2000
BACKENDS = {
    "hf_endpoint": hf_endpoint_tts.Backend,
    "hf_provider": hf_provider_tts.Backend,
    "hf_space": hf_space_tts.Backend,
    "local": local_tts.Backend,
}

BACKEND_NAME = os.environ.get("TTS_BACKEND", "").strip() or "hf_endpoint"
if BACKEND_NAME not in BACKENDS:
    raise RuntimeError(f"TTS_BACKEND must be one of {', '.join(BACKENDS)}, not {BACKEND_NAME!r}")
backend = BACKENDS[BACKEND_NAME]()

app = FastAPI(title="CSS Voicebot TTS")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.environ.get("CORS_ORIGINS", "*").split(",")],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    # The frontend reads these to show how long the voice took.
    expose_headers=["X-TTS-Backend", "X-TTS-Model", "X-TTS-Seconds", "X-Audio-Seconds"],
)


@app.get("/health")
def health() -> dict:
    """Always answers: a missing setting is reported as a problem, not as an error."""
    status = {"status": "ok", "backend": BACKEND_NAME, **backend.info()}
    try:
        voice = backend.effective_voice(voice_from_env())
        status["voice"] = voice.describe()
        status["model"] = backend.model(voice)
        status["speed"] = speed_from_env()
    except TTSError as error:
        status["status"] = "misconfigured"
        status["problem"] = str(error)
    return status


def _error(error: TTSError) -> HTTPException:
    headers = {"Retry-After": str(error.retry_after_seconds)} if isinstance(error, WarmingUp) else None
    return HTTPException(error.status_code, f"text-to-speech: {error}", headers=headers)


@app.post("/speak", response_class=Response, responses={200: {"content": {"audio/wav": {}}}})
async def speak(
    text: Annotated[str, Form(min_length=1, max_length=MAX_TEXT_CHARS)],
    language: Annotated[Literal["de", "fr", "it", "en"], Form()],
) -> Response:
    spoken = text_prep.prepare(text, language)
    if not spoken:
        raise HTTPException(400, "text has nothing to read aloud")
    started = time.perf_counter()
    try:
        voice = backend.effective_voice(voice_from_env())
        model = backend.model(voice)
        speed = speed_from_env()
        audio = await run_in_threadpool(backend.synthesize, spoken, language, voice)
        audio = await run_in_threadpool(change_speed, audio, speed)
    except TTSError as error:
        raise _error(error) from error
    seconds = wav_seconds(audio)
    return Response(
        content=audio,
        media_type="audio/wav",
        headers={
            "X-TTS-Backend": BACKEND_NAME,
            "X-TTS-Model": model,
            "X-TTS-Seconds": f"{time.perf_counter() - started:.2f}",
            "X-Audio-Seconds": "" if seconds is None else f"{seconds:.2f}",
        },
    )
