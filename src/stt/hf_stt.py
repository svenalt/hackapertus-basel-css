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
import tempfile
import time
import wave
from pathlib import Path
from typing import BinaryIO

import numpy as np
from faster_whisper.audio import decode_audio
from huggingface_hub import InferenceClient

DEFAULT_MODEL = "openai/whisper-large-v3"
DEFAULT_PROVIDER = os.environ.get("HF_STT_PROVIDER", "hf-inference")
SAMPLING_RATE = 16000  # what Whisper works with internally


class ProviderError(Exception):
    """The inference provider failed (token, quota, outage), not the audio."""


def _language_parameters(provider: str, language: str) -> dict:
    """Each provider takes the forced language in a different place."""
    if provider == "hf-inference":
        return {"generation_parameters": {"language": language}}
    return {"language": language}


def _write_wav(path: str, samples: np.ndarray) -> None:
    with wave.open(path, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLING_RATE)
        wav.writeframes((np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes())


def transcribe(
    audio: str | Path | BinaryIO,
    provider: str = DEFAULT_PROVIDER,
    model: str = DEFAULT_MODEL,
    language: str | None = None,
) -> dict:
    """Transcribe an audio file (path or file object, any format PyAV can decode)."""
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        raise ProviderError("HF_TOKEN is not set (put it in .env at the repo root)")

    client = InferenceClient(provider=provider, api_key=token, timeout=180)
    started = time.perf_counter()
    # Decoded locally into 16 kHz mono WAV, so browser uploads (webm/opus, mp4)
    # work with every provider and undecodable audio fails before the request.
    samples = decode_audio(str(audio) if isinstance(audio, Path) else audio, sampling_rate=SAMPLING_RATE)
    with tempfile.NamedTemporaryFile(suffix=".wav") as wav:
        _write_wav(wav.name, samples)
        try:
            # A path, not bytes: the client derives the Content-Type from the
            # suffix, hf-inference rejects requests without one.
            output = client.automatic_speech_recognition(
                wav.name,
                model=model,
                extra_body=_language_parameters(provider, language) if language else None,
            )
        except Exception as error:
            raise ProviderError(f"{provider}: {error}") from error
    return {
        "text": output.text.strip(),
        # The providers return no detected language, only the forced one is known.
        "language": language,
        "model": model,
        "provider": provider,
        "audio_seconds": round(len(samples) / SAMPLING_RATE, 2),
        "processing_seconds": round(time.perf_counter() - started, 2),
    }
