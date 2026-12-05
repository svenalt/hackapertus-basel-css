"""Database tables: CSS users, their chats, the messages of each chat and their documents.

Every message carries both its chat_id and the user_id of the chat's owner, also for the
assistant's replies; `role` tells who wrote it. A question can be about several documents
and a document can come up in several questions: message_documents links them. db.py
creates the tables.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now(UTC)


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    insurance_number: str = Field(unique=True, index=True, description="CSS insurance number, used to log in")
    first_name: str
    last_name: str
    email: str = Field(unique=True, index=True)
    preferred_language: str = Field(description="de, fr, it or en")
    password_hash: str = Field(description="Argon2 hash from pwdlib, never the password")
    created_at: datetime = Field(default_factory=now)


class Chat(SQLModel, table=True):
    __tablename__ = "chats"

    id: str = Field(primary_key=True, description="UUID chosen by the frontend for a new chat")
    user_id: int = Field(foreign_key="users.id", index=True)
    title: str = Field(description="Start of the first question")
    language: str
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now, index=True)


class Document(SQLModel, table=True):
    """A file a user sent in a chat, or one CSS sent them; the bytes are on disk under DOCUMENTS_DIR."""

    __tablename__ = "documents"

    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    chat_id: str | None = Field(
        default=None, foreign_key="chats.id", index=True, description="Chat it was uploaded in; None once that chat is deleted"
    )
    origin: str = Field(default="upload", description="upload: the user sent it in a chat; insurer: CSS sent it to the user")
    filename: str
    content_type: str
    size_bytes: int
    storage_path: str = Field(description="Path relative to DOCUMENTS_DIR")
    extracted_text: str | None = Field(default=None, description="The text the API read from it")
    pages: int | None = Field(default=None, description="Pages read, as in DocumentText")
    pages_total: int | None = Field(default=None, description="Pages of a PDF in all, as in DocumentText")
    kind: str | None = Field(default=None, description="pdf, word or image, as in DocumentText")
    truncated: bool = Field(default=False, description="Pages or text beyond the limits were left out")
    parts_json: str | None = Field(
        default=None, description="DocumentText.parts as JSON: where each part's text came from, for the prompts"
    )
    created_at: datetime = Field(default_factory=now)


class Message(SQLModel, table=True):
    __tablename__ = "messages"

    id: int | None = Field(default=None, primary_key=True)
    chat_id: str = Field(foreign_key="chats.id", index=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    role: str = Field(description="user or assistant")
    text: str = Field(description="The question (the transcript for audio) or the answer text")
    language: str
    input_type: str | None = Field(default=None, description="text or audio; only for the user's messages")
    answer_json: str | None = Field(default=None, description="The whole Answer as JSON; only for the assistant's messages")
    created_at: datetime = Field(default_factory=now)


class MessageDocument(SQLModel, table=True):
    """A document a question was about: sent with it, or picked from the user's documents."""

    __tablename__ = "message_documents"

    message_id: int = Field(foreign_key="messages.id", primary_key=True)
    document_id: int = Field(foreign_key="documents.id", primary_key=True, index=True)
    position: int = Field(description="Order in which the documents came with the question, from 0")
