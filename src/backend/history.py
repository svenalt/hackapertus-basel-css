"""A logged-in user's chats, messages and documents: storing them and the endpoints to read them.

POST /ask (app.py) calls start_chat, chat_turns, own_document, chat_documents,
store_document and save_exchange; the routes below let the frontend list chats, reopen one, delete one and
list and download documents. A user only
ever sees their own: anything else answers 404, as if it did not exist.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

import db
from auth import CurrentUser
from db import SessionDep
from models import Chat, Document, Message, MessageDocument, User, now
from schemas import Answer, DocumentPart, DocumentText, Language, Turn

TITLE_CHARS = 80

router = APIRouter(tags=["history"])


class ChatOut(BaseModel):
    id: str
    title: str
    language: Language
    created_at: datetime
    updated_at: datetime


class DocumentOut(BaseModel):
    id: int
    origin: Literal["upload", "insurer"] = Field(description="upload: sent by the user in a chat; insurer: sent by CSS")
    filename: str
    content_type: str
    size_bytes: int
    chat_id: str | None = Field(description="The latest chat that asked about it; None when none did or it was deleted")
    chat_title: str | None
    created_at: datetime = Field(description="When it was sent, or when it arrived from CSS")


class MessageOut(BaseModel):
    id: int
    role: str
    text: str
    input_type: str | None
    answer: Answer | None
    documents: list[DocumentOut] = Field(description="What the question was about, in the order sent; empty for an answer")
    created_at: datetime


# --- Storing, for POST /ask ----------------------------------------------------


def start_chat(session: Session, user: User, chat_id: str, question: str, language: str) -> Chat:
    """The user's chat with this id, created when it is new; 404 when it is someone else's."""
    chat = session.get(Chat, chat_id)
    if chat is None:
        chat = Chat(id=chat_id, user_id=user.id, title=question[:TITLE_CHARS], language=language)
        session.add(chat)
        session.commit()
        session.refresh(chat)
    elif chat.user_id != user.id:
        raise HTTPException(404, "chat not found")
    return chat


def chat_turns(session: Session, chat: Chat, limit: int) -> list[Turn]:
    """The latest turns of the chat, oldest first, as the answer step expects them."""
    messages = session.exec(
        select(Message).where(Message.chat_id == chat.id).order_by(col(Message.id).desc()).limit(limit)
    ).all()
    return [Turn(role=message.role, text=message.text[:2000]) for message in reversed(messages) if message.text]


def own_document(session: Session, user: User, document_id: int) -> Document:
    """One of the user's documents; 404 when there is none with this id or it is someone else's."""
    document = session.get(Document, document_id)
    if document is None or document.user_id != user.id:
        raise HTTPException(404, "document not found")
    return document


def document_text(document: Document) -> DocumentText:
    """The text read from a stored document when it arrived, as the answer step expects it.

    With the origin of each part (text layer or read off an image), so the prompts treat
    the digits of a photo as possibly misread, as when the document was sent.
    """
    if document.extracted_text is None:
        raise HTTPException(422, "no text was read from this document")
    kind = document.kind
    if kind is None:  # stored without it (the mock statements): judged by the content type
        if document.content_type.startswith("image/"):
            kind = "image"
        elif document.content_type == "application/pdf":
            kind = "pdf"
        else:
            kind = "word"
    parts = [DocumentPart.model_validate(part) for part in json.loads(document.parts_json)] if document.parts_json else []
    return DocumentText(
        filename=document.filename,
        kind=kind,
        pages=document.pages or 1,
        pages_total=document.pages_total,
        text=document.extracted_text,
        truncated=document.truncated,
        parts=parts,
    )


def chat_documents(session: Session, chat: Chat) -> list[Document]:
    """The documents of the latest question in the chat that had any: follow-up questions are about them too."""
    latest = session.exec(
        select(MessageDocument.message_id)
        .join(Message, col(MessageDocument.message_id) == col(Message.id))
        .where(Message.chat_id == chat.id)
        .order_by(col(Message.id).desc())
    ).first()
    if latest is None:
        return []
    return list(
        session.exec(
            select(Document)
            .join(MessageDocument, col(MessageDocument.document_id) == col(Document.id))
            .where(MessageDocument.message_id == latest)
            .order_by(col(MessageDocument.position))
        ).all()
    )


def store_document(
    session: Session,
    user: User,
    chat: Chat,
    data: bytes,
    filename: str | None,
    content_type: str | None,
    read: DocumentText | None,
) -> Document:
    """Saves a document sent with a question: the file under DOCUMENTS_DIR, its row and the text read from it."""
    name = Path(filename or "dokument").name or "dokument"
    relative = Path(str(user.id)) / f"{uuid.uuid4().hex}{Path(name).suffix.lower()[:10]}"
    path = db.documents_dir() / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    document = Document(
        user_id=user.id,
        chat_id=chat.id,
        filename=name,
        content_type=content_type or "application/octet-stream",
        size_bytes=len(data),
        storage_path=relative.as_posix(),
        extracted_text=read.text if read else None,
        pages=read.pages if read else None,
        pages_total=read.pages_total if read else None,
        kind=read.kind if read else None,
        truncated=read.truncated if read else False,
        parts_json=json.dumps([part.model_dump() for part in read.parts]) if read and read.parts else None,
    )
    session.add(document)
    session.flush()
    return document


def save_exchange(
    session: Session,
    user: User,
    chat: Chat,
    *,
    question: str,
    input_type: str,
    language: str,
    answer: Answer,
    documents: Sequence[Document] = (),
) -> None:
    """Stores the question, linked to the documents it was about (store_document, own_document), and the answer."""
    message = Message(
        chat_id=chat.id,
        user_id=user.id,
        role="user",
        text=question,
        language=language,
        input_type=input_type,
    )
    session.add(message)
    session.flush()
    for position, document in enumerate(documents):
        session.add(MessageDocument(message_id=message.id, document_id=document.id, position=position))
    session.add(
        Message(
            chat_id=chat.id,
            user_id=user.id,
            role="assistant",
            text=answer.text,
            language=answer.language,
            answer_json=answer.model_dump_json(),
        )
    )
    chat.updated_at = now()
    session.add(chat)
    session.commit()


# --- Reading, for the frontend --------------------------------------------------


def _own_chat(session: Session, user: User, chat_id: str) -> Chat:
    chat = session.get(Chat, chat_id)
    if chat is None or chat.user_id != user.id:
        raise HTTPException(404, "chat not found")
    return chat


def _document_out(document: Document, chat: Chat | None) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        origin=document.origin,
        filename=document.filename,
        content_type=document.content_type,
        size_bytes=document.size_bytes,
        chat_id=chat.id if chat else None,
        chat_title=chat.title if chat else None,
        created_at=document.created_at,
    )


@router.get("/chats", response_model=list[ChatOut])
def list_chats(user: CurrentUser, session: SessionDep) -> list[Chat]:
    """The user's chats, the most recently used first."""
    return session.exec(select(Chat).where(Chat.user_id == user.id).order_by(col(Chat.updated_at).desc())).all()


@router.get("/chats/{chat_id}/messages", response_model=list[MessageOut])
def list_messages(chat_id: str, user: CurrentUser, session: SessionDep) -> list[MessageOut]:
    chat = _own_chat(session, user, chat_id)
    messages = session.exec(select(Message).where(Message.chat_id == chat.id).order_by(col(Message.id))).all()
    documents: dict[int, list[DocumentOut]] = {}
    for message_id, document in session.exec(
        select(MessageDocument.message_id, Document)
        .join(Document, col(MessageDocument.document_id) == col(Document.id))
        .join(Message, col(MessageDocument.message_id) == col(Message.id))
        .where(Message.chat_id == chat.id)
        .order_by(col(MessageDocument.message_id), col(MessageDocument.position))
    ).all():
        documents.setdefault(message_id, []).append(_document_out(document, chat))
    return [
        MessageOut(
            id=message.id,
            role=message.role,
            text=message.text,
            input_type=message.input_type,
            answer=Answer.model_validate_json(message.answer_json) if message.answer_json else None,
            documents=documents.get(message.id, []),
            created_at=message.created_at,
        )
        for message in messages
    ]


@router.delete("/chats/{chat_id}", status_code=204)
def delete_chat(chat_id: str, user: CurrentUser, session: SessionDep) -> Response:
    """Deletes the chat and its messages; its documents stay, without a chat."""
    chat = _own_chat(session, user, chat_id)
    messages = session.exec(select(Message).where(Message.chat_id == chat.id)).all()
    ids = [message.id for message in messages]
    for link in session.exec(select(MessageDocument).where(col(MessageDocument.message_id).in_(ids))).all():
        session.delete(link)
    session.flush()
    for message in messages:
        session.delete(message)
    for document in session.exec(select(Document).where(Document.chat_id == chat.id)).all():
        document.chat_id = None
        session.add(document)
    session.flush()
    session.delete(chat)
    session.commit()
    return Response(status_code=204)


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(user: CurrentUser, session: SessionDep) -> list[DocumentOut]:
    """The user's documents, the newest first, each with the latest chat that asked about it."""
    documents = session.exec(
        select(Document).where(Document.user_id == user.id).order_by(col(Document.created_at).desc(), col(Document.id).desc())
    ).all()
    latest: dict[int, Chat] = {}
    for document_id, chat in session.exec(
        select(MessageDocument.document_id, Chat)
        .join(Message, col(MessageDocument.message_id) == col(Message.id))
        .join(Chat, col(Message.chat_id) == col(Chat.id))
        .where(Message.user_id == user.id)
        .order_by(col(Message.id))
    ).all():
        latest[document_id] = chat
    return [_document_out(document, latest.get(document.id)) for document in documents]


@router.get("/documents/{document_id}/file")
def download_document(document_id: int, user: CurrentUser, session: SessionDep) -> FileResponse:
    document = session.get(Document, document_id)
    if document is None or document.user_id != user.id:
        raise HTTPException(404, "document not found")
    path = db.documents_dir() / document.storage_path
    if not path.is_file():
        raise HTTPException(404, "document file is missing")
    # Always a download, never shown inline: the content type came from the uploader.
    return FileResponse(
        path,
        media_type=document.content_type,
        filename=document.filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )
