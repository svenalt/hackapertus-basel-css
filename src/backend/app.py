"""Voicebot API: one endpoint for questions as text or audio.

Run from src/backend:
    uv run uvicorn app:app --reload --port 8000

    curl -F language=de -F text="Was ist der Unterschied zwischen Franchise und Selbstbehalt?" http://localhost:8000/ask
    curl -F language=de -F audio=@../../data/01_basel_frage01.wav http://localhost:8000/ask
    curl -F language=de -F text="Was muss ich davon selber zahlen?" -F document=@rechnung.pdf http://localhost:8000/ask

Without a login the API keeps no conversation: the frontend sends the earlier turns
in the `history` field with every request. With a login (Authorization: Bearer, see
auth.py) the question, its document and the answer are stored in the user's chat
(history.py), and the earlier turns come from there. README.md describes the fields.
"""

from __future__ import annotations

import os
import secrets
import time
import uuid
from contextlib import ExitStack
from typing import Annotated

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import TypeAdapter, ValidationError
from sqlmodel import Session

load_dotenv()  # .env at the repo root; in a container, pass variables with --env-file

import auth  # noqa: E402
import db  # noqa: E402
import demo  # noqa: E402
import documents  # noqa: E402
import history as chat_history  # noqa: E402
import pipeline  # noqa: E402  (reads its configuration from the environment loaded above)
from models import Chat  # noqa: E402
from schemas import AskResponse, Language, Transcript, Turn  # noqa: E402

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
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(chat_history.router)


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Protects the endpoint (and the gateway quota behind it) when API_KEY is set."""
    expected = os.environ.get("API_KEY")
    if expected and not (x_api_key and secrets.compare_digest(x_api_key.encode(), expected.encode())):
        raise HTTPException(401, "missing or wrong X-API-Key header")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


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
    chat_id: Annotated[str | None, Form(max_length=100)] = None,
    token: Annotated[str | None, Depends(auth.oauth2_scheme)] = None,
) -> AskResponse:
    with ExitStack() as stack:
        session = stack.enter_context(Session(db.engine())) if token else None
        return await _ask(language, text, audio, document, session_id, history, chat_id, token, session)


async def _ask(
    language: Language,
    text: str | None,
    audio: UploadFile | None,
    document: UploadFile | None,
    session_id: str | None,
    history: str | None,
    chat_id: str | None,
    token: str | None,
    session: Session | None,
) -> AskResponse:
    started = time.perf_counter()
    # Logged in: the chat is stored, and its earlier turns replace the history field.
    user = auth.user_from_token(session, token) if session and token else None
    chat = None
    if user:
        chat_id = chat_id or str(uuid.uuid4())
        chat = session.get(Chat, chat_id)
        if chat is not None and chat.user_id != user.id:
            raise HTTPException(404, "chat not found")
    try:
        if chat is not None:
            turns = chat_history.chat_turns(session, chat, MAX_HISTORY_TURNS)
        elif user:
            turns = []
        else:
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

    if user:
        chat = chat_history.start_chat(session, user, chat_id, question, language)
        session_id = chat.id

    step = time.perf_counter()
    try:
        if dummy:
            result = demo.answer(question, with_document=read is not None)
        else:
            result = await pipeline.answer(question, language, session_id, turns, read.text if read else None)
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
            document_bytes=document_bytes,
            document_name=document.filename if document else None,
            document_type=document.content_type if document else None,
            read=read,
        )
    timings["total_seconds"] = round(time.perf_counter() - started, 3)

    return AskResponse(
        input_type="audio" if transcript else "text",
        transcript=transcript,
        document=read,
        answer=result,
        timings=timings,
        chat_id=chat.id if chat else None,
    )
