"""HTTP API for speech-to-text.

Run from src/stt (reads .env at the repo root):
    uv run uvicorn api:app --port 8001

    curl -F file=@../../data/01_basel_frage01.wav http://localhost:8001/transcribe

STT_BACKEND chooses where Whisper runs: "local" (default, faster-whisper on
this machine) or "hf" (Hugging Face Inference Providers, needs HF_TOKEN;
HF_STT_PROVIDER picks "hf-inference" or "fal-ai").
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

import hf_stt  # noqa: E402  (reads HF_STT_PROVIDER from the environment loaded above)
import whisper_stt  # noqa: E402

BACKEND = os.environ.get("STT_BACKEND", "local")
if BACKEND not in ("local", "hf"):
    raise RuntimeError(f'STT_BACKEND must be "local" or "hf", not "{BACKEND}"')
DEFAULT_MODEL = hf_stt.DEFAULT_MODEL if BACKEND == "hf" else whisper_stt.DEFAULT_MODEL

app = FastAPI(title="CSS Voicebot STT")


@app.get("/health")
def health() -> dict:
    status = {"status": "ok", "backend": BACKEND, "default_model": DEFAULT_MODEL}
    if BACKEND == "hf":
        status["provider"] = hf_stt.DEFAULT_PROVIDER
    return status


def _transcribe(file, model: str, language: str | None) -> dict:
    if BACKEND == "hf":
        return hf_stt.transcribe(file, model=model, language=language)
    return whisper_stt.transcribe(file, model, language)


@app.post("/transcribe")
async def transcribe(
    file: UploadFile = File(...),
    language: str | None = Form(None),
    model: str = Form(DEFAULT_MODEL),
) -> dict:
    if language is not None and language not in whisper_stt.ALLOWED_LANGUAGES:
        raise HTTPException(400, f"language must be one of {whisper_stt.ALLOWED_LANGUAGES}")
    try:
        return await run_in_threadpool(_transcribe, file.file, model, language)
    except hf_stt.ProviderError as error:
        raise HTTPException(502, f"speech-to-text provider failed: {error}") from error
    except Exception as error:  # undecodable audio, unknown model name
        raise HTTPException(422, f"could not transcribe audio: {error}") from error
