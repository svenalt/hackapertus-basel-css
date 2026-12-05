"""HTTP API for text-to-speech: the voicebot reads its answers aloud with Qwen3-TTS.

Run from src/tts (reads .env at the repo root):
    uv run uvicorn api:app --port 8002

    curl -F language=de -F text="Der Selbstbehalt ist auf 700 Franken pro Jahr begrenzt." \
        http://localhost:8002/speak --output test.wav

TTS_BACKEND chooses where Qwen3-TTS runs, behind the same interface:
"hf_endpoint" (default, your own Hugging Face Inference Endpoint),
"hf_provider" (serverless through Together, no clone), "hf_space" (the public
Qwen/Qwen3-TTS Space) or "local" (this machine). README.md compares them.

TTS_GERMAN chooses the German voice: "hochdeutsch" (default, TTS_BACKEND) or
"schweizerdeutsch" (Orpheus with a Swiss German adapter, orpheus_tts.py; French,
Italian and English stay with TTS_BACKEND).

The frontend fetches the audio here, separately from /ask: when this service
is down or not configured, the chat still works, only reading aloud does not.
"""

from __future__ import annotations

import os
import re
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Callable, Literal

import anyio

from dotenv import load_dotenv
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

import hf_endpoint_tts  # noqa: E402
import hf_provider_tts  # noqa: E402
import hf_space_tts  # noqa: E402
import local_tts  # noqa: E402
import orpheus_tts  # noqa: E402
import ordering  # noqa: E402
import text_prep  # noqa: E402
from common import TTSError, Voice, WarmingUp, change_speed, speed_from_env, voice_from_env, wav_seconds  # noqa: E402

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

GERMAN_VARIANTS = ("hochdeutsch", "schweizerdeutsch")
GERMAN = os.environ.get("TTS_GERMAN", "").strip().lower() or "hochdeutsch"
if GERMAN not in GERMAN_VARIANTS:
    raise RuntimeError(f"TTS_GERMAN must be one of {', '.join(GERMAN_VARIANTS)}, not {GERMAN!r}")
swiss_backend = orpheus_tts.backend_from_env() if GERMAN == "schweizerdeutsch" else None


# A model on this machine reads one text at a time, in the order asked (ordering.py).
generation_lock = ordering.FifoLock()
audio_cache = ordering.AudioCache()


def _runs_here(chosen) -> bool:
    return getattr(chosen, "name", "") in ("orpheus_mlx", "orpheus_local", "local")


def _route(language: str):
    """The backend for this language and the voice it reads with."""
    if language == "de" and swiss_backend is not None:
        # Orpheus has its own speakers (ORPHEUS_VOICE); the Qwen voice settings do not apply.
        return swiss_backend, Voice(speaker=orpheus_tts.voice_from_env())
    return backend, backend.effective_voice(voice_from_env())

@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Loads the Swiss German model in the background, so the first sentence does not wait."""
    if swiss_backend is not None and hasattr(swiss_backend, "preload"):

        def load() -> None:
            try:
                swiss_backend.preload()
            except TTSError as error:
                print(f"text-to-speech: Swiss German voice not ready: {error}")

        threading.Thread(target=load, daemon=True).start()
    yield


app = FastAPI(title="CSS Voicebot TTS", lifespan=lifespan)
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
    status["german"] = GERMAN
    if swiss_backend is not None:
        swiss = {"backend": swiss_backend.name, "model": swiss_backend.model(None), **swiss_backend.info()}
        try:
            swiss["voice"] = swiss_backend.describe_voice()
        except TTSError as error:
            status["status"] = "misconfigured"
            status["problem"] = str(error)
        status["swiss_german"] = swiss
    return status


def _error(error: TTSError) -> HTTPException:
    headers = {"Retry-After": str(error.retry_after_seconds)} if isinstance(error, WarmingUp) else None
    return HTTPException(error.status_code, f"text-to-speech: {error}", headers=headers)


@app.post("/speak", response_class=Response, responses={200: {"content": {"audio/wav": {}}}})
async def speak(
    request: Request,
    text: Annotated[str, Form(min_length=1, max_length=MAX_TEXT_CHARS)],
    language: Annotated[Literal["de", "fr", "it", "en"], Form()],
) -> Response:
    spoken = text_prep.prepare(text, language)
    if not spoken:
        raise HTTPException(400, "text has nothing to read aloud")
    started = time.perf_counter()

    def gone() -> bool:
        """The caller left (a dropped sentence of the call): its turn in line is skipped."""
        try:
            return anyio.from_thread.run(request.is_disconnected)
        except Exception:  # noqa: BLE001 - when in doubt, the text is read
            return False

    try:
        chosen, voice = _route(language)
        model = chosen.model(voice)
        speed = speed_from_env()
        key = (chosen.name, model, repr(voice), language, spoken, speed)
        audio = audio_cache.get(key)
        if audio is None and _runs_here(chosen) and len(_sentences(text)) > 1:
            audio = await run_in_threadpool(_from_sentences, chosen, text, language, voice, model, speed, gone)
        if audio is None:
            audio = await run_in_threadpool(_synthesize, chosen, spoken, language, voice, speed, gone)
            audio_cache.put(key, spoken, audio)
    except Abandoned:
        return Response(status_code=499)  # nobody is waiting for this answer
    except TTSError as error:
        raise _error(error) from error
    seconds = wav_seconds(audio)
    return Response(
        content=audio,
        media_type="audio/wav",
        headers={
            "X-TTS-Backend": BACKEND_NAME if chosen is backend else chosen.name,
            "X-TTS-Model": model,
            "X-TTS-Seconds": f"{time.perf_counter() - started:.2f}",
            "X-Audio-Seconds": "" if seconds is None else f"{seconds:.2f}",
        },
    )


# The full stop of a date ("ab dem 1. Januar") ends no sentence, as in the frontend.
_SENTENCE_END = re.compile(r"(?<=[.!?…])(?<!\d\.)\s+|(?<=\d\.)\s+(?=\S+[\s.,;:!?])(?!(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\b)")


_CLAUSE_END = re.compile(r"(?<=,)\s+")
LONG_SENTENCE = 80
MIN_PIECE = 30
SHORT_TAIL = 20


def _sentences(text: str) -> list[str]:
    """The pieces of a text as the call reads them: its sentences, a long one split at commas.

    The same rule as speechPieces() in the frontend (speech-queue.ts): a piece read
    in the call is then found in the cache when the whole answer is read again.
    """
    return [piece for part in _SENTENCE_END.split(text) if part.strip() for piece in _clauses(part.strip())]


def _clauses(sentence: str) -> list[str]:
    """A sentence longer than LONG_SENTENCE in pieces of at least MIN_PIECE characters, cut after commas."""
    if len(sentence) <= LONG_SENTENCE:
        return [sentence]
    pieces, current = [], ""
    for clause in _CLAUSE_END.split(sentence):
        current = f"{current} {clause}" if current else clause
        if len(current) >= MIN_PIECE:
            pieces.append(current)
            current = ""
    if current:
        if pieces and len(current) < SHORT_TAIL:
            pieces[-1] += f" {current}"
        else:
            pieces.append(current)
    return pieces


def _from_sentences(
    chosen, text: str, language: str, voice: Voice, model: str, speed: float, gone: Callable[[], bool] = lambda: False
) -> bytes | None:
    """A long answer, put together from the audio of its sentences.

    In a call each sentence was read on its own and is cached; reading the whole answer
    aloud again then takes no new generation. A cached piece may span up to three
    sentences (the greeting goes with the first one); what is missing is made sentence by
    sentence, in order, and cached as well.
    """
    parts = _sentences(text)

    def key(spoken: str) -> tuple:
        return (chosen.name, model, repr(voice), language, spoken, speed)

    def cached(start: int, end: int) -> bytes | None:
        return audio_cache.get(key(text_prep.prepare(" ".join(parts[start:end]), language)))

    if not any(cached(i, j) for i in range(len(parts)) for j in range(i + 1, min(len(parts), i + 3) + 1)):
        return None  # nothing of it was read before: made as a whole, as any text
    pieces, index = [], 0
    while index < len(parts):
        for end in range(min(len(parts), index + 3), index, -1):  # the longest cached piece first
            if (audio := cached(index, end)) is not None:
                pieces.append(audio)
                index = end
                break
        else:
            spoken = text_prep.prepare(parts[index], language)
            if spoken:
                audio = _synthesize(chosen, spoken, language, voice, speed, gone)
                audio_cache.put(key(spoken), spoken, audio)
                pieces.append(audio)
            index += 1
    if not pieces:
        raise TTSError("the text has nothing to read aloud")
    return ordering.join_wavs(pieces)


class Abandoned(Exception):
    """The caller of /speak left before its text was read."""


def _synthesize(
    chosen, spoken: str, language: str, voice: Voice, speed: float, gone: Callable[[], bool] = lambda: False
) -> bytes:
    """A whole WAV; a model on this machine reads one text after another, in order.

    A text whose caller has left by its turn is skipped: in a call, the sentences of a
    replaced answer are cancelled, and the valid ones should not wait for them.
    """
    if _runs_here(chosen):
        with generation_lock.hold():
            if gone():
                raise Abandoned
            audio = chosen.synthesize(spoken, language, voice)
    else:
        audio = chosen.synthesize(spoken, language, voice)
    return change_speed(audio, speed)
