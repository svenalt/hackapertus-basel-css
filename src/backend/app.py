"""Voicebot API: one endpoint for questions as text or audio.

Run from src/backend:
    uv run uvicorn app:app --reload --port 8000

    curl -F language=de -F text="Was ist der Unterschied zwischen Franchise und Selbstbehalt?" http://localhost:8000/ask
    curl -F language=de -F audio=@../../data/01_basel_frage01.wav http://localhost:8000/ask
    curl -F language=de -F text="Was muss ich davon selber zahlen?" -F document=@rechnung.pdf http://localhost:8000/ask

The API keeps no conversation: the frontend sends the earlier turns in the
`history` field with every request. README.md describes the fields.

    curl -H 'Content-Type: application/json' -d '{"turn_id": "<turn_id of the answer>", "rating": "down", "reason": "unclear"}' http://localhost:8000/feedback

With INTERACTION_LOG_DIR set, each answer and each rating leaves a line without
the text of the conversation (interactions.py).
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import time
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import TypeAdapter, ValidationError

load_dotenv()  # .env at the repo root; in a container, pass variables with --env-file

import demo  # noqa: E402
import documents  # noqa: E402
import interactions  # noqa: E402
import pipeline  # noqa: E402  (reads its configuration from the environment loaded above)
import voice  # noqa: E402
from schemas import AskResponse, Feedback, Language, Transcript, Turn  # noqa: E402

log = logging.getLogger(__name__)
pipeline.backend()  # fail at startup, not on the first question, when CSS_APP_BACKEND is wrong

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


@app.post("/ask", response_model=AskResponse, dependencies=[Depends(require_api_key)])
async def ask(
    language: Annotated[Language, Form()],
    text: Annotated[str | None, Form(max_length=MAX_TEXT_CHARS)] = None,
    audio: Annotated[UploadFile | None, File()] = None,
    document: Annotated[
        UploadFile | None,
        File(description="PDF, Word document (.docx) or photo (JPEG, PNG, HEIC/HEIF, DNG, WebP) the question is about"),
    ] = None,
    session_id: Annotated[str | None, Form(max_length=100)] = None,
    history: Annotated[str | None, Form(max_length=MAX_HISTORY_CHARS)] = None,
) -> AskResponse:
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

    timings: dict[str, float] = {}
    dummy = pipeline.backend() == "dummy"
    read = None
    if document_bytes and dummy:
        # The demo reads nothing: a photo would otherwise go to the gateway.
        read = demo.document(document_bytes, document.filename)
    elif document_bytes:
        step = time.perf_counter()
        try:
            read = await documents.read(document_bytes, document.filename)
        except documents.UnsupportedDocument as error:
            raise HTTPException(415, str(error)) from error
        except documents.InvalidDocument as error:
            raise HTTPException(422, f"could not read document: {error}") from error
        except documents.ReadingFailed as error:
            raise HTTPException(502, f"reading the document failed: {error}") from error
        timings["document_seconds"] = round(time.perf_counter() - step, 3)
    transcript = None
    if audio_bytes and dummy:
        # The demo plays its script: the recording stands for the next script question.
        transcript = Transcript(text=demo.spoken_question(turns), language=language)
        question = transcript.text
    elif audio_bytes:
        step = time.perf_counter()
        try:
            transcript = await pipeline.transcribe(
                audio_bytes, audio.filename or "audio", audio.content_type, language
            )
        except pipeline.InvalidAudio as error:
            raise HTTPException(422, f"could not transcribe audio: {error}") from error
        except httpx.HTTPError as error:
            raise HTTPException(502, f"speech-to-text service failed: {error!r}") from error
        timings["stt_seconds"] = round(time.perf_counter() - step, 3)
        question = transcript.text.strip()
        if not question:
            raise HTTPException(422, "no speech recognised in the audio")

    step = time.perf_counter()
    try:
        if dummy:
            result = demo.answer(question, with_document=read is not None)
        else:
            result = await pipeline.answer(question, language, session_id, turns, read.text if read else None)
    except pipeline.LLMError as error:
        raise HTTPException(502, f"language model failed: {error}") from error
    timings["answer_seconds"] = round(time.perf_counter() - step, 3)
    timings["total_seconds"] = round(time.perf_counter() - started, 3)

    response = AskResponse(
        turn_id=str(uuid.uuid4()),
        input_type="audio" if transcript else "text",
        transcript=transcript,
        document=read,
        answer=result,
        timings=timings,
    )
    interactions.record_turn(response, language, session_id, len(turns))
    return response


def _turns(history: str | None) -> list[Turn]:
    try:
        return HISTORY.validate_json(history)[-MAX_HISTORY_TURNS:] if history else []
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in problem['loc']) or 'history'}: {problem['msg']}"
            for problem in error.errors()
        )
        raise HTTPException(
            422, f"history must be a JSON array of {{role: user|assistant, text}}: {problems}"
        ) from error


def _line(event: dict) -> bytes:
    return (json.dumps(event, ensure_ascii=False) + "\n").encode()


@app.post(
    "/ask/stream",
    dependencies=[Depends(require_api_key)],
    response_class=StreamingResponse,
    responses={200: {"content": {"application/x-ndjson": {}}}},
)
async def ask_stream(
    language: Annotated[Language, Form()],
    text: Annotated[str | None, Form(max_length=MAX_TEXT_CHARS)] = None,
    audio: Annotated[UploadFile | None, File()] = None,
    session_id: Annotated[str | None, Form(max_length=100)] = None,
    history: Annotated[str | None, Form(max_length=MAX_HISTORY_CHARS)] = None,
) -> StreamingResponse:
    """The answer sentence by sentence, for the phone call (voice.py). One JSON object per line:

    {"type": "transcript", "transcript": {...}}   only for audio, right after speech recognition
    {"type": "sentence", "text": "..."}           each sentence as soon as it is written and checked
    {"type": "final", "response": {...}}          the whole AskResponse; its answer text is what was spoken
    {"type": "error", "status": 502, "detail": "..."}   instead of final, when the model fails

    Same fields as /ask, without a document. Errors before the answer starts
    (input, speech recognition) are plain HTTP errors, as with /ask.
    """
    started = time.perf_counter()
    turns = _turns(history)
    question = text.strip() if text else ""
    audio_bytes = await audio.read(MAX_AUDIO_BYTES + 1) if audio else b""
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(413, f"audio is larger than {MAX_AUDIO_BYTES // (1024 * 1024)} MB")
    if bool(question) == bool(audio_bytes):
        raise HTTPException(422, "send exactly one of the form fields 'text' or 'audio'")

    timings: dict[str, float] = {}
    transcript = None
    if audio_bytes and pipeline.backend() == "dummy":
        transcript = Transcript(text=demo.spoken_question(turns), language=language)
        question = transcript.text
    elif audio_bytes:
        step = time.perf_counter()
        try:
            transcript = await pipeline.transcribe(audio_bytes, audio.filename or "audio", audio.content_type, language)
        except pipeline.InvalidAudio as error:
            raise HTTPException(422, f"could not transcribe audio: {error}") from error
        except httpx.HTTPError as error:
            raise HTTPException(502, f"speech-to-text service failed: {error!r}") from error
        timings["stt_seconds"] = round(time.perf_counter() - step, 3)
        question = transcript.text.strip()
        if not question:
            raise HTTPException(422, "no speech recognised in the audio")

    async def events() -> AsyncIterator[bytes]:
        if transcript:
            yield _line({"type": "transcript", "transcript": transcript.model_dump()})
        step = time.perf_counter()
        try:
            async for event in voice.answer_stream(question, language, session_id, turns):
                if event["type"] == "sentence":
                    timings.setdefault("first_sentence_seconds", round(time.perf_counter() - started, 3))
                    yield _line(event)
                    continue
                timings["answer_seconds"] = round(time.perf_counter() - step, 3)
                timings["total_seconds"] = round(time.perf_counter() - started, 3)
                response = AskResponse(
                    turn_id=str(uuid.uuid4()),
                    input_type="audio" if transcript else "text",
                    transcript=transcript,
                    answer=event["answer"],
                    timings=timings,
                )
                interactions.record_turn(response, language, session_id, len(turns))
                yield _line({"type": "final", "response": response.model_dump()})
        except pipeline.LLMError as error:
            log.warning("streamed answer failed: %s", error)
            yield _line({"type": "error", "status": 502, "detail": f"language model failed: {error}"})

    # No buffering on the way (nginx reads X-Accel-Buffering): each sentence leaves at once.
    return StreamingResponse(
        events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
