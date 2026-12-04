"""Whisper transcription with faster-whisper (CTranslate2).

Open weights (MIT), runs fully local: CPU with int8 on a laptop, GPU with
float16 in the sovereign deployment. Swiss German audio is transcribed with
language "de", which makes Whisper write Standard German.
"""

from __future__ import annotations

import os
import time
from functools import lru_cache
from typing import BinaryIO

import ctranslate2
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio

DEFAULT_MODEL = os.environ.get("WHISPER_MODEL", "large-v3-turbo")
DEVICE = os.environ.get("WHISPER_DEVICE", "auto")
# int8 is by far the fastest on CPU; on a GPU the weights stay float16.
COMPUTE_TYPE = os.environ.get(
    "WHISPER_COMPUTE_TYPE", "float16" if ctranslate2.get_cuda_device_count() else "int8"
)

# The voicebot only serves these languages. Restricting detection avoids
# dialects being mistaken for e.g. Dutch or Luxembourgish.
ALLOWED_LANGUAGES = ("de", "fr", "it", "en")


@lru_cache(maxsize=1)
def load_model(name: str = DEFAULT_MODEL) -> WhisperModel:
    # maxsize=1: only one model in memory, the large ones need ~2-3 GB each.
    return WhisperModel(name, device=DEVICE, compute_type=COMPUTE_TYPE)


def transcribe(
    audio: str | BinaryIO,
    model: str = DEFAULT_MODEL,
    language: str | None = None,
    prompt: str | None = None,
) -> dict:
    """Transcribe an audio file (path or file object, any format PyAV can decode).

    language forces the spoken language instead of detecting it; prompt is
    vocabulary Whisper should lean towards (stt_prompts.py).
    """
    whisper = load_model(model)
    started = time.perf_counter()
    samples = decode_audio(audio, sampling_rate=16000)

    segments, info = whisper.transcribe(samples, language=language, beam_size=5, initial_prompt=prompt)
    if info.language not in ALLOWED_LANGUAGES:
        probs = dict(info.all_language_probs or [])
        best = max(ALLOWED_LANGUAGES, key=lambda lang: probs.get(lang, 0.0))
        segments, info = whisper.transcribe(samples, language=best, beam_size=5)
    text = " ".join(segment.text.strip() for segment in segments)
    elapsed = time.perf_counter() - started
    return {
        "text": text,
        "language": info.language,
        "language_probability": round(info.language_probability, 3),
        "model": model,
        "prompted": bool(prompt),
        "audio_seconds": round(info.duration, 2),
        "processing_seconds": round(elapsed, 2),
    }
