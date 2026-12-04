"""Whisper transcription through Hugging Face Inference Providers.

Same open weights as whisper_stt.py, but run on a hosted GPU instead of the
laptop CPU: a few seconds per file instead of minutes. Needs HF_TOKEN (a
fine-grained token with "Make calls to Inference Providers") in .env.

Providers serving openai/whisper-large-v3 with the speech-recognition task:
"hf-inference" (Hugging Face) and "fal-ai". Neither is a Swiss host, so this is
for testing, not for the sovereign deployment.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from huggingface_hub import InferenceClient

DEFAULT_MODEL = "openai/whisper-large-v3"
DEFAULT_PROVIDER = os.environ.get("HF_STT_PROVIDER", "hf-inference")


def _language_parameters(provider: str, language: str) -> dict:
    """Each provider takes the forced language in a different place."""
    if provider == "hf-inference":
        return {"generation_parameters": {"language": language}}
    return {"language": language}


def transcribe(
    audio: str | Path,
    provider: str = DEFAULT_PROVIDER,
    model: str = DEFAULT_MODEL,
    language: str | None = None,
) -> dict:
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        raise RuntimeError("HF_TOKEN is not set (put it in .env at the repo root)")

    client = InferenceClient(provider=provider, api_key=token, timeout=180)
    started = time.perf_counter()
    # A path, not bytes: the client derives the Content-Type from the suffix,
    # hf-inference rejects requests without one.
    output = client.automatic_speech_recognition(
        str(audio),
        model=model,
        extra_body=_language_parameters(provider, language) if language else None,
    )
    return {
        "text": output.text.strip(),
        "model": model,
        "provider": provider,
        "processing_seconds": round(time.perf_counter() - started, 2),
    }
