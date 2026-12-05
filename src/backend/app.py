"""Voicebot API: one endpoint for questions as text or audio.

Run from src/backend:
    uv run uvicorn app:app --reload --port 8000

    curl -F language=de -F text="Was ist der Unterschied zwischen Franchise und Selbstbehalt?" http://localhost:8000/ask
    curl -F language=de -F audio=@../../data/01_basel_frage01.wav http://localhost:8000/ask
    curl -F language=de -F text="Was muss ich davon selber zahlen?" -F document=@rechnung.pdf http://localhost:8000/ask
    curl -F language=de -F text="Was muss ich zahlen?" -F document=@rechnung.pdf -F document=@abrechnung.pdf http://localhost:8000/ask

Without a login the API keeps no conversation: the frontend sends the earlier turns
in the `history` field with every request. With a login (Authorization: Bearer, see
auth.py) the question, its documents and the answer are stored in the user's chat
(history.py), and the earlier turns come from there. README.md describes the fields.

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
from contextlib import nullcontext
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from typing import Annotated, get_args

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import TypeAdapter, ValidationError
from sqlmodel import Session

load_dotenv()  # .env at the repo root; in a container, pass variables with --env-file

import anonymize  # noqa: E402
import auth  # noqa: E402
import db  # noqa: E402
import demo  # noqa: E402
import documents  # noqa: E402
import interactions  # noqa: E402
import history as chat_history  # noqa: E402
import pipeline  # noqa: E402  (reads its configuration from the environment loaded above)
import prompts  # noqa: E402
from models import Chat  # noqa: E402
from schemas import (  # noqa: E402
    AnswerEvent,
    AskEvent,
    AskResponse,
    DocumentText,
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
MAX_DOCUMENTS = int(os.environ.get("MAX_DOCUMENTS", "10"))  # per question: each photo is one reading call to a model
MAX_TEXT_CHARS = 2000
MAX_HISTORY_TURNS = 10  # older turns are dropped: the prompt stays short, and a follow-up refers to recent ones
MAX_HISTORY_CHARS = 100_000
HISTORY = TypeAdapter(list[Turn])

app = FastAPI(title="CSS Voicebot API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.environ.get("CORS_ORIGINS", "*").split(",")],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(chat_history.router)


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Protects the endpoint (and the gateway quota behind it) when API_KEY is set."""
    expected = os.environ.get("API_KEY")
    if expected and not (x_api_key and secrets.compare_digest(x_api_key.encode(), expected.encode())):
        raise HTTPException(401, "missing or wrong X-API-Key header")


def ui_language() -> str | None:
    """The interface language UI_LANGUAGE sets (de, fr, it or en); None: the device's language decides."""
    value = os.environ.get("UI_LANGUAGE", "").strip().lower()
    if not value:
        return None
    if value not in get_args(Language):
        raise ValueError(f"UI_LANGUAGE must be one of {', '.join(get_args(Language))} or empty, not {value!r}")
    return value


ui_language()  # fail at startup, not when the app loads, when UI_LANGUAGE is wrong


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": interactions.version()}


@app.get("/config")
def config() -> dict:
    """Settings the frontend reads at its start: the interface language from UI_LANGUAGE."""
    return {"ui_language": ui_language()}


@app.post("/feedback", status_code=204, dependencies=[Depends(require_api_key)])
def feedback(rating: Feedback) -> None:
    """A person's rating of one answer. Kept only when INTERACTION_LOG_DIR is set."""
    interactions.record_feedback(rating)


@dataclass
class Upload:
    """A document sent with a question."""

    data: bytes
    name: str | None
    content_type: str | None


@dataclass
class Asked:
    """The form fields of one question, checked and read."""

    language: Language
    question: str  # empty for a spoken question, and for documents sent alone
    audio: bytes
    audio_name: str
    audio_type: str | None
    uploads: list[Upload]  # documents sent with the question, in the order sent
    session_id: str | None
    turns: list[Turn]
    spoken: bool = False  # the phone call: the short format, read aloud while it is written
    chat_id: str | None = None  # logged in: the stored chat to continue; none starts a new one
    document_ids: list[int] = field(default_factory=list)  # logged in: the user's stored documents, as well
    token: str | None = None  # the login (auth.py); without one nothing is stored
    started: float = field(default_factory=time.perf_counter)


async def read_question(
    language: Annotated[Language, Form()],
    text: Annotated[str | None, Form(max_length=MAX_TEXT_CHARS)] = None,
    audio: Annotated[UploadFile | None, File()] = None,
    document: Annotated[
        # An empty part (a browser's form with no file chosen) comes as an empty string.
        list[UploadFile | str] | None,
        File(
            description="PDF, Word document (.docx) or photo (JPEG, PNG, HEIC/HEIF, DNG, WebP) the question is about;"
            " the field can come several times"
        ),
    ] = None,
    session_id: Annotated[str | None, Form(max_length=100)] = None,
    history: Annotated[str | None, Form(max_length=MAX_HISTORY_CHARS)] = None,
    spoken: Annotated[bool, Form()] = False,
    chat_id: Annotated[str | None, Form(max_length=100)] = None,
    document_id: Annotated[
        list[int] | None,
        Form(description="Logged in: one of the user's documents (GET /documents) the question is about; can come several times"),
    ] = None,
    token: Annotated[str | None, Depends(auth.oauth2_scheme)] = None,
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
    uploads = []
    for upload in document or []:
        data = b"" if isinstance(upload, str) else await upload.read(MAX_DOCUMENT_BYTES + 1)
        if not data:
            continue  # browsers send an empty file part when no file was chosen
        if len(data) > MAX_DOCUMENT_BYTES:
            raise HTTPException(413, f"document {upload.filename!r} is larger than {MAX_DOCUMENT_BYTES // (1024 * 1024)} MB")
        uploads.append(Upload(data, upload.filename, upload.content_type))
    document_ids = list(dict.fromkeys(document_id or []))  # the same document once
    # Documents may come alone: they then answer the question that asked for them (_stored_turn).
    if (question and audio_bytes) or not (question or audio_bytes or uploads or document_ids):
        raise HTTPException(422, "send exactly one of the form fields 'text' or 'audio', or only documents")
    if len(uploads) + len(document_ids) > MAX_DOCUMENTS:
        raise HTTPException(413, f"at most {MAX_DOCUMENTS} documents per question")
    return Asked(
        language=language,
        question=question,
        audio=audio_bytes,
        audio_name=(audio.filename if audio else None) or "audio",
        audio_type=audio.content_type if audio else None,
        uploads=uploads,
        session_id=session_id,
        turns=turns,
        spoken=spoken,
        chat_id=chat_id,
        document_ids=document_ids,
        token=token,
        started=started,
    )


async def _read_document(upload: Upload, several: bool) -> DocumentText:
    """The text of a document sent with the question; a document that cannot be read raises HTTPException."""
    which = f"document {upload.name!r}" if several else "document"
    try:
        return await documents.read(upload.data, upload.name)
    except documents.UnsupportedDocument as error:
        raise HTTPException(415, f"{which}: {error}" if several else str(error)) from error
    except documents.InvalidDocument as error:
        raise HTTPException(422, f"could not read {which}: {error}") from error
    except documents.ReadingFailed as error:
        raise HTTPException(502, f"reading the {which} failed: {error}") from error


async def _turn(asked: Asked, emit: Callable[[AskEvent], None] | None = None) -> AskResponse:
    """Document to text, speech to text, question to answer; a step that fails raises HTTPException.

    emit gets what is known before the answer is finished: the transcript, and
    the text of the answer in pieces (pipeline.answer, preview).
    """
    with Session(db.engine()) if asked.token else nullcontext() as session:
        return await _stored_turn(asked, emit, session)


async def _stored_turn(asked: Asked, emit: Callable[[AskEvent], None] | None, session: Session | None) -> AskResponse:
    """_turn, which also stores the exchange in the user's chat when logged in (session open)."""
    language, question, turns = asked.language, asked.question, asked.turns
    session_id = asked.session_id
    # Logged in: the chat is stored, and its earlier turns replace the history field.
    user = auth.user_from_token(session, asked.token) if session and asked.token else None
    chat = None
    chat_id = asked.chat_id or str(uuid.uuid4())
    # A question without a document is about the chat's latest ones, if it had any.
    earlier_documents = []
    if user:
        chat = session.get(Chat, chat_id)
        if chat is not None and chat.user_id != user.id:
            raise HTTPException(404, "chat not found")
        turns = chat_history.chat_turns(session, chat, MAX_HISTORY_TURNS) if chat is not None else []
        earlier_documents = chat_history.chat_documents(session, chat) if chat is not None else []
    elif asked.document_ids:
        raise HTTPException(401, "document_id needs a login", headers={"WWW-Authenticate": "Bearer"})
    if not question and not asked.audio:
        # Documents sent alone: about the question that asked for them, else to be explained.
        question = prompts.question_for_documents(turns, language, len(asked.uploads) + len(asked.document_ids))
    timings: dict[str, float] = {}
    dummy = pipeline.backend() == "dummy"
    # The user's documents: their text was read when they arrived, so they are not read again.
    stored = [chat_history.own_document(session, user, id) for id in asked.document_ids] if user else []
    reads = [chat_history.document_text(document) for document in stored]
    if asked.uploads and dummy:
        # The demo reads nothing: a photo would otherwise go to the gateway.
        reads += [demo.document(upload.data, upload.name) for upload in asked.uploads]
    elif asked.uploads:
        step = time.perf_counter()
        reads += await asyncio.gather(*(_read_document(upload, len(asked.uploads) > 1) for upload in asked.uploads))
        timings["document_seconds"] = round(time.perf_counter() - step, 3)
    read = reads[0] if reads else None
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
    if user:
        chat = chat_history.start_chat(session, user, chat_id, question, language)
        session_id = chat.id

    def preview(piece: str, language: str | None = None) -> None:
        # How long the person waited for the first words of the answer.
        timings.setdefault("first_text_seconds", round(time.perf_counter() - asked.started, 3))
        emit(TextEvent(text=piece, language=language if language in ("de", "fr", "it", "en") else None))

    step = time.perf_counter()
    try:
        if dummy:
            result = demo.answer(question, with_document=read is not None)
        else:
            # A follow-up question is about the documents of the latest question that had any.
            about = reads or [chat_history.document_text(d) for d in earlier_documents if d.extracted_text]
            result = await pipeline.answer(
                question,
                language,
                session_id,
                turns,
                about[0] if len(about) == 1 else None,
                **({"documents": about} if len(about) > 1 else {}),
                **({"preview": preview} if emit else {}),
                **({"spoken": True} if asked.spoken else {}),
            )
    except pipeline.LLMError as error:
        raise HTTPException(502, f"language model failed: {error}") from error
    timings["answer_seconds"] = round(time.perf_counter() - step, 3)
    if user:
        chat_history.save_exchange(
            session,
            user,
            chat,
            question=question,
            input_type="audio" if transcript else "text",
            language=language,
            answer=result,
            documents=stored
            + [
                chat_history.store_document(session, user, chat, upload.data, upload.name, upload.content_type, text)
                for upload, text in zip(asked.uploads, reads[len(stored) :], strict=True)
            ],
        )
    timings["total_seconds"] = round(time.perf_counter() - asked.started, 3)

    response = AskResponse(
        turn_id=str(uuid.uuid4()),
        input_type="audio" if transcript else "text",
        transcript=transcript,
        question=question,
        document=read,
        documents=reads,
        answer=result,
        timings=timings,
        chat_id=chat.id if chat else None,
    )
    interactions.record_turn(response, language, session_id, len(turns))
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
