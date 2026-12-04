"""Whisper on the GPU of an Apple Silicon Mac with MLX (STT_BACKEND=mlx).

The fastest way to transcribe on a Mac: large-v3-turbo needs about a second for
a 20-second question on an M5, where faster-whisper on the CPU (STT_BACKEND=local)
takes several and a hosted provider adds upload and queueing. The audio stays on
the machine. Needs the mlx extra (uv sync --extra mlx); the model (~1.6 GB) is
downloaded from Hugging Face on first use.
"""

from __future__ import annotations

import os
import threading
import time
from typing import BinaryIO

import numpy as np
from faster_whisper.audio import decode_audio

from whisper_stt import ALLOWED_LANGUAGES

DEFAULT_MODEL = os.environ.get("MLX_WHISPER_MODEL", "mlx-community/whisper-large-v3-turbo")
SAMPLING_RATE = 16000


def model_label(model: str = DEFAULT_MODEL) -> str:
    """The model as shown in responses: a local folder only by its name, never its path."""
    return os.path.basename(model.rstrip("/")) if os.path.isdir(model) else model


# MLX runs one model on one GPU: two requests at once would only slow each other down.
_lock = threading.Lock()


def _run(samples: np.ndarray, model: str, language: str | None, prompt: str | None) -> dict:
    import mlx_whisper  # only on Apple Silicon with the mlx extra

    with _lock:
        return mlx_whisper.transcribe(
            samples,
            path_or_hf_repo=model,
            language=language,
            initial_prompt=prompt,
            # Each segment on its own: a prompt carried over makes Whisper repeat itself.
            condition_on_previous_text=False,
            verbose=None,
        )


def warm_up(model: str = DEFAULT_MODEL) -> None:
    """Downloads and loads the model now, so the first question does not wait for it."""
    _run(np.zeros(SAMPLING_RATE, dtype=np.float32), model, "de", None)


def transcribe(
    audio: str | BinaryIO,
    model: str = DEFAULT_MODEL,
    language: str | None = None,
    prompt: str | None = None,
) -> dict:
    """Same contract as whisper_stt.transcribe."""
    started = time.perf_counter()
    samples = decode_audio(audio, sampling_rate=SAMPLING_RATE)
    result = _run(samples, model, language, prompt)
    if result.get("language") not in ALLOWED_LANGUAGES:
        # A dialect detected as Dutch or Luxembourgish: German is by far the likeliest.
        result = _run(samples, model, "de", prompt)
    return {
        "text": result["text"].strip(),
        "language": result["language"],
        "model": model_label(model),
        "prompted": bool(prompt),
        "audio_seconds": round(len(samples) / SAMPLING_RATE, 2),
        "processing_seconds": round(time.perf_counter() - started, 2),
    }
