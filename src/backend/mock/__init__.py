"""Mock users with past chats and statements of benefits, added to the database for demos.

What is here (README.md lists the logins and how to run the scripts):
  users.py          the users: login, name, address, deductible
  conversations.py  their past chats, written by hand
  invoices/         their statements of benefits, written by make_invoices.py (list: invoices.json)
  add_user.py       adds one more user by hand

db.engine() calls seed() after it creates the tables, unless NO_MOCK_DB is set (any
value but 0, false or no). A user whose insurance number is already there is left as
it is, so restarts add nothing twice and changes made in the app stay.

The passwords are known to everyone who reads this file: set NO_MOCK_DB=1 on any
installation that real people use.

The answers to general questions are written by hand from the knowledge base (kb/),
in the form the voicebot stores them, so a reopened chat looks like a real one. Each
user also has 2 to 5 synthetic statements of benefits (make_invoices.py writes them
to invoices/), stored as documents CSS sent them (origin "insurer"), dated when they
arrived. The user asked about each of them in a chat of its own, except the newest,
which is still unread: the answer is the one the voicebot gives for a statement,
worked out by statement.py and explanation.py from the PDF.
"""

from __future__ import annotations

import io
import json
import logging
import os
import uuid
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from pypdf import PdfReader

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

import db
import explanation
import history
import knowledge
import pipeline
import statement
from auth import password_hash
from models import Chat, Document, Message, User
from schemas import Answer

from .conversations import conversations
from .users import PASSWORD, USERS

log = logging.getLogger(__name__)

FILES = Path(__file__).parent
INVOICES = FILES / "invoices.json"  # written by make_invoices.py

def enabled() -> bool:
    """Whether the mock entries are added: yes unless NO_MOCK_DB is set."""
    return os.environ.get("NO_MOCK_DB", "").strip().lower() in {"", "0", "false", "no"}


def _answer(text: str, cited: list[str], language: str) -> Answer:
    entries = knowledge.entries()
    return Answer(
        text=text,
        type="answer",
        language=language,
        sources=pipeline._sources([entries[id] for id in cited if id in entries], language),
    )


def seed(engine: Engine) -> int:
    """Adds the mock users that are not there yet, with their chats; returns how many."""
    added = 0
    invoices: dict[str, list[dict]] = {}
    for invoice in json.loads(INVOICES.read_text()) if INVOICES.exists() else []:
        invoices.setdefault(invoice["user"], []).append(invoice)
    with Session(engine) as session:
        for n, mock in enumerate(USERS):
            number = mock.insurance_number
            if session.exec(select(User).where(User.insurance_number == number)).first():
                continue
            user = User(
                insurance_number=number,
                first_name=mock.first_name,
                last_name=mock.last_name,
                email=mock.email,
                preferred_language=mock.language,
                password_hash=password_hash.hash(PASSWORD),
            )
            session.add(user)
            session.flush()
            # Two conversations per user in their language, then a chat for each of their statements of benefits.
            written = conversations(mock.language)
            chats = [written[n % len(written)], written[(n + 1) % len(written)]]
            for days_ago, turns in zip((9, 4), chats):
                chat = history.start_chat(session, user, str(uuid.uuid4()), turns[0][0], mock.language)
                for question, text, cited in turns:
                    history.save_exchange(
                        session, user, chat, question=question, input_type="text", language=mock.language,
                        answer=_answer(text, cited, mock.language),
                    )
                _backdate(session, chat, timedelta(days=days_ago))
            statements = sorted(invoices.get(number, []), key=lambda invoice: invoice["issued"])
            for k, invoice in enumerate(statements):
                _statement(session, user, invoice, asked=k < len(statements) - 1, language=mock.language)
            added += 1
        session.commit()
    if added:
        log.warning("added %d mock users with known passwords (src/backend/mock); set NO_MOCK_DB=1 to leave them out", added)
    return added


def _statement(session: Session, user: User, invoice: dict, asked: bool, language: str) -> None:
    """A statement of benefits CSS sent the user; asked: with a chat about it and the voicebot's answer."""
    path = FILES / invoice["file"]
    data = path.read_bytes()
    pages = PdfReader(io.BytesIO(data)).pages
    text = "\n\n".join((page.extract_text() or "").strip() for page in pages)
    printed = statement.read(text)
    share = statement.split(printed) if printed else None
    if share is None:  # make_invoices.py writes only statements that add up; tests check it
        log.warning("mock statement %s does not add up, left out", invoice["file"])
        return
    relative = Path(str(user.id)) / f"{uuid.uuid4().hex}.pdf"
    stored = db.documents_dir() / relative
    stored.parent.mkdir(parents=True, exist_ok=True)
    stored.write_bytes(data)
    issued = date.fromisoformat(invoice["issued"])
    document = Document(
        user_id=user.id,
        origin="insurer",
        filename=path.name,
        content_type="application/pdf",
        size_bytes=len(data),
        storage_path=relative.as_posix(),
        extracted_text=text,
        pages=len(pages),
        created_at=datetime.combine(issued, time(8)).replace(tzinfo=UTC),  # arrived in the morning
    )
    session.add(document)
    session.flush()
    if not asked:
        return
    chat = history.start_chat(session, user, str(uuid.uuid4()), invoice["question"], language)
    history.save_exchange(
        session, user, chat, question=invoice["question"], input_type="text", language=language,
        answer=_answer(explanation.steps(share, language), ["franchise", "selbstbehalt"], language),
        documents=[document],
    )
    # Asked a few days after the statement arrived, at 10:00.
    asked = datetime.combine(issued + timedelta(days=2), time(10))
    _backdate(session, chat, chat.created_at.replace(tzinfo=None) - asked)


def _backdate(session: Session, chat: Chat, shift: timedelta) -> None:
    """Moves a chat, its messages and documents back in time, so the chat list has dates to show."""
    chat.created_at -= shift
    chat.updated_at -= shift
    for message in session.exec(select(Message).where(Message.chat_id == chat.id)):
        message.created_at -= shift
    for document in session.exec(select(Document).where(Document.chat_id == chat.id)):
        document.created_at -= shift
    session.add(chat)
