"""HTTP API for speech-to-text.

Run from src/stt (reads .env at the repo root):
    uv run uvicorn api:app --port 8001

    curl -F file=@../../data/01_basel_frage01.wav http://localhost:8001/transcribe

STT_BACKEND chooses where Whisper runs: "local" (default, faster-whisper on
this machine), "mlx" (the GPU of an Apple Silicon Mac, fastest there; needs
`uv sync --extra mlx`, see mlx_stt.py) or "hf" (Hugging Face Inference
Providers, needs HF_TOKEN; HF_STT_PROVIDER picks "fal-ai" or "hf-inference").

Send `language` whenever it is known (the voicebot sends the user's app
language): Whisper then skips language detection and gets the vocabulary prompt
for that language from stt_prompts.py. hf-inference takes no prompt.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

import hf_stt  # noqa: E402  (reads HF_STT_PROVIDER from the environment loaded above)
import mlx_stt  # noqa: E402  (reads MLX_WHISPER_MODEL)
import stt_prompts  # noqa: E402
import whisper_stt  # noqa: E402

BACKEND = os.environ.get("STT_BACKEND", "local")
if BACKEND not in ("local", "mlx", "hf"):
    raise RuntimeError(f'STT_BACKEND must be "local", "mlx" or "hf", not "{BACKEND}"')
DEFAULT_MODEL = {"hf": hf_stt.DEFAULT_MODEL, "mlx": mlx_stt.DEFAULT_MODEL}.get(BACKEND, whisper_stt.DEFAULT_MODEL)

app = FastAPI(title="CSS Voicebot STT")

if BACKEND == "mlx":
    # Loading takes a few seconds (and the first time a download): not on the first question.
    threading.Thread(target=mlx_stt.warm_up, daemon=True).start()


@app.get("/health")
def health() -> dict:
    model = mlx_stt.model_label(DEFAULT_MODEL) if BACKEND == "mlx" else DEFAULT_MODEL
    status = {"status": "ok", "backend": BACKEND, "default_model": model}
    if BACKEND == "hf":
        status["provider"] = hf_stt.DEFAULT_PROVIDER
    return status


def _transcribe(file, model: str, language: str | None) -> dict:
    prompt = stt_prompts.for_language(language)
    if BACKEND == "hf":
        return hf_stt.transcribe(file, model=model, language=language, prompt=prompt)
    if BACKEND == "mlx":
        return mlx_stt.transcribe(file, model, language, prompt)
    return whisper_stt.transcribe(file, model, language, prompt)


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
