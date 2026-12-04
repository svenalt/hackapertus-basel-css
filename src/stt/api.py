"""HTTP API for speech-to-text.

Run from src/stt:
    uv run uvicorn api:app --port 8001

    curl -F file=@../../data/01_basel_frage01.wav http://localhost:8001/transcribe
"""

from __future__ import annotations

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

import whisper_stt

app = FastAPI(title="CSS Voicebot STT")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "default_model": whisper_stt.DEFAULT_MODEL}


@app.post("/transcribe")
async def transcribe(
    file: UploadFile = File(...),
    language: str | None = Form(None),
    model: str = Form(whisper_stt.DEFAULT_MODEL),
) -> dict:
    if language is not None and language not in whisper_stt.ALLOWED_LANGUAGES:
        raise HTTPException(400, f"language must be one of {whisper_stt.ALLOWED_LANGUAGES}")
    try:
        return await run_in_threadpool(whisper_stt.transcribe, file.file, model, language)
    except Exception as error:  # undecodable audio, unknown model name
        raise HTTPException(422, f"could not transcribe audio: {error}") from error
