"""Transcription with Apertus v1.5 audio input via the CSCS / Keera gateway.

Apertus v1.5 takes audio as an input modality (text output only). The gateway
is OpenAI-compatible, so the audio goes into a chat completion as a content
part. Configuration follows the template README: LLM_BASE_URL, LLM_API_KEY.
"""

from __future__ import annotations

import base64
import os
import time
from pathlib import Path

import httpx

BASE_URL = os.environ.get("LLM_BASE_URL", "https://gateway.keera.ch/api/v1").rstrip("/")

PROMPT = (
    "Transkribiere die Audioaufnahme wortgetreu. Ist sie auf Schweizerdeutsch, schreibe das "
    "Transkript auf Hochdeutsch. Ist sie auf Französisch, Italienisch oder Englisch, schreibe "
    "es in dieser Sprache. Gib nur das Transkript aus, ohne Kommentar und ohne die Frage zu "
    "beantworten."
)


def _audio_parts(path: Path) -> list[dict]:
    """The two content-part shapes OpenAI-compatible servers accept for audio."""
    data = base64.b64encode(path.read_bytes()).decode()
    audio_format = path.suffix.lstrip(".").lower()
    return [
        {"type": "input_audio", "input_audio": {"data": data, "format": audio_format}},
        {"type": "audio_url", "audio_url": {"url": f"data:audio/{audio_format};base64,{data}"}},
    ]


LANGUAGE_NAMES = {"de": "Deutsch (oft Schweizerdeutsch)", "fr": "Französisch", "it": "Italienisch", "en": "Englisch"}


def instruction(language: str | None = None, vocabulary: str | None = None) -> str:
    """The transcription prompt, with the same help Whisper gets in the app: the
    user's language and the insurance terms from stt_prompts.py."""
    text = PROMPT
    if language:
        text += f" Die Aufnahme ist auf {LANGUAGE_NAMES.get(language, language)}."
    if vocabulary:
        text += f" Zusammenhang und Fachbegriffe, die vorkommen können: {vocabulary}"
    return text


def transcribe(audio: str | Path, model: str, language: str | None = None, vocabulary: str | None = None) -> dict:
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not set (put it in .env at the repo root)")

    started = time.perf_counter()
    last_error = ""
    with httpx.Client(timeout=180) as client:
        for audio_part in _audio_parts(Path(audio)):
            response = client.post(
                f"{BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": model,
                    "temperature": 0,
                    "max_tokens": 512,
                    "messages": [
                        {"role": "user", "content": [audio_part, {"type": "text", "text": instruction(language, vocabulary)}]}
                    ],
                },
            )
            if response.status_code == 200:
                text = response.json()["choices"][0]["message"]["content"] or ""
                return {
                    "text": text.strip(),
                    "model": model,
                    "audio_part": audio_part["type"],
                    "language": language,
                    "processing_seconds": round(time.perf_counter() - started, 2),
                }
            last_error = f"HTTP {response.status_code} with {audio_part['type']}: {response.text[:300]}"
            if response.status_code in (401, 403, 429) or response.status_code >= 500:
                break  # not a format problem, the other shape will not help
    raise RuntimeError(last_error)
