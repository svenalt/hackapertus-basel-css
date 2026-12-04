"""Voicebot API: one endpoint for questions as text or audio.

Run from src/backend:
    uv run uvicorn app:app --reload --port 8000

    curl -F language=de -F text="Was ist der Unterschied zwischen Franchise und Selbstbehalt?" http://localhost:8000/ask
    curl -F language=de -F audio=@../../data/01_basel_frage01.wav http://localhost:8000/ask
    curl -F language=de -F text="Was muss ich davon selber zahlen?" -F document=@rechnung.pdf http://localhost:8000/ask

The API keeps no conversation: the frontend sends the earlier turns in the
`history` field with every request. README.md describes the fields.

POST /ask/stream takes the same fields and answers in events, one JSON object
per line: the transcript once the speech is recognised, the text of the answer
sentence by sentence while the model writes it, then the response of POST /ask.

    curl -N -F language=de -F text="Was ist der Unterschied zwischen Franchise und Selbstbehalt?" http://localhost:8000/ask/stream

    curl -H 'Content-Type: application/json' -d '{"turn_id": "<turn_id of the answer>", "rating": "down", "reason": "unclear"}' http://localhost:8000/feedback

With INTERACTION_LOG_DIR set, each answer and each rating leaves a line without
the text of the conversation (interactions.py).
"""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
import time
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Annotated

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import TypeAdapter, ValidationError

load_dotenv()  # .env at the repo root; in a container, pass variables with --env-file

import anonymize  # noqa: E402
import demo  # noqa: E402
import documents  # noqa: E402
import interactions  # noqa: E402
import pipeline  # noqa: E402  (reads its configuration from the environment loaded above)
from schemas import (  # noqa: E402
    AnswerEvent,
    AskEvent,
    AskResponse,
    ErrorEvent,
    Feedback,
    Language,
    TextEvent,
    Transcript,
    TranscriptEvent,
    Turn,
)

log = logging.getLogger(__name__)

pipeline.backend()  # fail at startup, not on the first question, when CSS_APP_BACKEND is wrong
anonymize.load()  # the same for PII_MODEL, and the first rating does not wait for the model

MAX_AUDIO_BYTES = int(os.environ.get("MAX_AUDIO_MB", "15")) * 1024 * 1024
MAX_DOCUMENT_BYTES = int(os.environ.get("MAX_DOCUMENT_MB", "30")) * 1024 * 1024  # a raw photo (DNG) has 15 to 25 MB
MAX_TEXT_CHARS = 2000
MAX_HISTORY_TURNS = 10  # older turns are dropped: the prompt stays short, and a follow-up refers to recent ones
MAX_HISTORY_CHARS = 100_000
HISTORY = TypeAdapter(list[Turn])

app = FastAPI(title="CSS Voicebot API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.environ.get("CORS_ORIGINS", "*").split(",")],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Protects the endpoint (and the gateway quota behind it) when API_KEY is set."""
    expected = os.environ.get("API_KEY")
    if expected and not (x_api_key and secrets.compare_digest(x_api_key.encode(), expected.encode())):
        raise HTTPException(401, "missing or wrong X-API-Key header")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": interactions.version()}


@app.post("/feedback", status_code=204, dependencies=[Depends(require_api_key)])
def feedback(rating: Feedback) -> None:
    """A person's rating of one answer. Kept only when INTERACTION_LOG_DIR is set."""
    interactions.record_feedback(rating)


@dataclass
class Asked:
    """The form fields of one question, checked and read."""

    language: Language
    question: str  # empty for a spoken question
    audio: bytes
    audio_name: str
    audio_type: str | None
    document: bytes
    document_name: str | None
    session_id: str | None
    turns: list[Turn]
    spoken: bool = False  # the phone call: the short format, read aloud while it is written
    started: float = field(default_factory=time.perf_counter)


async def read_question(
    language: Annotated[Language, Form()],
    text: Annotated[str | None, Form(max_length=MAX_TEXT_CHARS)] = None,
    audio: Annotated[UploadFile | None, File()] = None,
    document: Annotated[
        UploadFile | None,
        File(description="PDF, Word document (.docx) or photo (JPEG, PNG, HEIC/HEIF, DNG, WebP) the question is about"),
    ] = None,
    session_id: Annotated[str | None, Form(max_length=100)] = None,
    history: Annotated[str | None, Form(max_length=MAX_HISTORY_CHARS)] = None,
    spoken: Annotated[bool, Form()] = False,
) -> Asked:
    """The question of POST /ask and POST /ask/stream; a field that is wrong ends the request here."""
    started = time.perf_counter()
    try:
        turns = HISTORY.validate_json(history)[-MAX_HISTORY_TURNS:] if history else []
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in problem['loc']) or 'history'}: {problem['msg']}"
            for problem in error.errors()
        )
        raise HTTPException(
            422, f"history must be a JSON array of {{role: user|assistant, text}}: {problems}"
        ) from error
    question = text.strip() if text else ""
    # Browsers send an empty file part when no file was chosen, so empty audio counts as absent.
    audio_bytes = await audio.read(MAX_AUDIO_BYTES + 1) if audio else b""
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(413, f"audio is larger than {MAX_AUDIO_BYTES // (1024 * 1024)} MB")
    if bool(question) == bool(audio_bytes):
        raise HTTPException(422, "send exactly one of the form fields 'text' or 'audio'")
    document_bytes = await document.read(MAX_DOCUMENT_BYTES + 1) if document else b""
    if len(document_bytes) > MAX_DOCUMENT_BYTES:
        raise HTTPException(413, f"document is larger than {MAX_DOCUMENT_BYTES // (1024 * 1024)} MB")
    return Asked(
        language=language,
        question=question,
        audio=audio_bytes,
        audio_name=(audio.filename if audio else None) or "audio",
        audio_type=audio.content_type if audio else None,
        document=document_bytes,
        document_name=document.filename if document else None,
        session_id=session_id,
        turns=turns,
        spoken=spoken,
        started=started,
    )


async def _turn(asked: Asked, emit: Callable[[AskEvent], None] | None = None) -> AskResponse:
    """Document to text, speech to text, question to answer; a step that fails raises HTTPException.

    emit gets what is known before the answer is finished: the transcript, and
    the text of the answer in pieces (pipeline.answer, preview).
    """
    language, question, turns = asked.language, asked.question, asked.turns
    timings: dict[str, float] = {}
    dummy = pipeline.backend() == "dummy"
    read = None
    if asked.document and dummy:
        # The demo reads nothing: a photo would otherwise go to the gateway.
        read = demo.document(asked.document, asked.document_name)
    elif asked.document:
        step = time.perf_counter()
        try:
            read = await documents.read(asked.document, asked.document_name)
        except documents.UnsupportedDocument as error:
            raise HTTPException(415, str(error)) from error
        except documents.InvalidDocument as error:
            raise HTTPException(422, f"could not read document: {error}") from error
        except documents.ReadingFailed as error:
            raise HTTPException(502, f"reading the document failed: {error}") from error
        timings["document_seconds"] = round(time.perf_counter() - step, 3)
    transcript = None
    if asked.audio and dummy:
        # The demo plays its script: the recording stands for the next script question.
        transcript = Transcript(text=demo.spoken_question(turns), language=language)
        question = transcript.text
    elif asked.audio:
        step = time.perf_counter()
        try:
            transcript = await pipeline.transcribe(asked.audio, asked.audio_name, asked.audio_type, language)
        except pipeline.InvalidAudio as error:
            raise HTTPException(422, f"could not transcribe audio: {error}") from error
        except httpx.HTTPError as error:
            raise HTTPException(502, f"speech-to-text service failed: {error!r}") from error
        timings["stt_seconds"] = round(time.perf_counter() - step, 3)
        question = transcript.text.strip()
        if not question:
            raise HTTPException(422, "no speech recognised in the audio")
    if transcript and emit:
        emit(TranscriptEvent(transcript=transcript))

    def preview(piece: str) -> None:
        # How long the person waited for the first words of the answer.
        timings.setdefault("first_text_seconds", round(time.perf_counter() - asked.started, 3))
        emit(TextEvent(text=piece))

    step = time.perf_counter()
    try:
        if dummy:
            result = demo.answer(question, with_document=read is not None)
        else:
            result = await pipeline.answer(
                question,
                language,
                asked.session_id,
                turns,
                read.text if read else None,
                **({"preview": preview} if emit else {}),
                **({"spoken": True} if asked.spoken else {}),
            )
    except pipeline.LLMError as error:
        raise HTTPException(502, f"language model failed: {error}") from error
    timings["answer_seconds"] = round(time.perf_counter() - step, 3)
    timings["total_seconds"] = round(time.perf_counter() - asked.started, 3)

    response = AskResponse(
        turn_id=str(uuid.uuid4()),
        input_type="audio" if transcript else "text",
        transcript=transcript,
        document=read,
        answer=result,
        timings=timings,
    )
    interactions.record_turn(response, language, asked.session_id, len(turns))
    return response


@app.post("/ask", response_model=AskResponse, dependencies=[Depends(require_api_key)])
async def ask(asked: Annotated[Asked, Depends(read_question)]) -> AskResponse:
    return await _turn(asked)


@app.post(
    "/ask/stream",
    dependencies=[Depends(require_api_key)],
    response_class=StreamingResponse,
    responses={200: {"content": {"application/x-ndjson": {}}, "description": "One event per line (schemas.AskEvent)"}},
)
async def ask_stream(asked: Annotated[Asked, Depends(read_question)]) -> StreamingResponse:
    """POST /ask in events, so the app shows the transcript and the first sentences while the rest is written.

    A wrong field is answered with its status as in POST /ask. A step that
    fails later (speech to text, document, model) is the error event: the
    status of the response is 200 by then.
    """
    events: asyncio.Queue[AskEvent | None] = asyncio.Queue()

    async def answer() -> None:
        try:
            events.put_nowait(AnswerEvent(response=await _turn(asked, events.put_nowait)))
        except HTTPException as error:
            events.put_nowait(ErrorEvent(status=error.status_code, detail=str(error.detail)))
        except Exception:
            log.exception("POST /ask/stream failed")
            events.put_nowait(ErrorEvent(status=500, detail="Internal Server Error"))
        finally:
            events.put_nowait(None)

    async def lines() -> AsyncIterator[str]:
        task = asyncio.create_task(answer())
        try:
            while (event := await events.get()) is not None:
                yield event.model_dump_json() + "\n"
        finally:
            task.cancel()  # the app is gone: the model stops writing for nobody

    # X-Accel-Buffering: nginx passes each line on when it comes instead of collecting them.
    return StreamingResponse(
        lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
    )
