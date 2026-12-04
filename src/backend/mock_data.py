"""Mock users with past chats and a document, added to the database for demos.

db.engine() calls seed() after it creates the tables, unless NO_MOCK_DB is set (any
value but 0, false or no). A user whose insurance number is already there is left as
it is, so restarts add nothing twice and changes made in the app stay.

The passwords are known to everyone who reads this file: set NO_MOCK_DB=1 on any
installation that real people use.

The answers are written by hand from the knowledge base (kb/), in the form the
voicebot stores them, so a reopened chat looks like a real one. The document is the
synthetic statement of benefits of the challenge (data/synthetic_leistungsabrechnung.pdf).
"""

from __future__ import annotations

import logging
import os
import uuid
from datetime import timedelta
from pathlib import Path

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

import history
import knowledge
import pipeline
from auth import password_hash
from models import Chat, Document, Message, User
from schemas import Answer, DocumentText

log = logging.getLogger(__name__)

FILES = Path(__file__).parent / "mock_files"
BILL = FILES / "synthetic_leistungsabrechnung.pdf"

USERS = [
    # insurance number, first name, last name
    ("1111", "Sven", "Sven"),
    ("2222", "Joaquin", "Joaquin"),
    ("3333", "Alba", "Alba"),
    ("4444", "Reto", "Reto"),
    ("5555", "Daniele", "Daniele"),
]
PASSWORD = "password"

# Conversations: each turn is (question, answer text, knowledge base entries cited).
CONVERSATIONS: list[list[tuple[str, str, list[str]]]] = [
    [
        (
            "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
            "Die Franchise ist ein fester Jahresbetrag, den Sie selbst bezahlen, bevor sich die "
            "Krankenversicherung beteiligt; für Erwachsene sind es mindestens 300 Franken. Von den "
            "Kosten darüber bezahlen Sie 10 Prozent Selbstbehalt, höchstens 700 Franken im Jahr. "
            "Den Rest übernimmt die Krankenversicherung.",
            ["franchise", "selbstbehalt", "selbstbehalt-hoechstbetrag"],
        ),
        (
            "Und wenn ich die Franchise schon erreicht habe?",
            "Dann bezahlen Sie nur noch den Selbstbehalt: 10 Prozent der weiteren Kosten, bis im "
            "selben Kalenderjahr 700 Franken erreicht sind. Danach übernimmt die Krankenversicherung "
            "die Kosten der Grundversicherung bis Ende Jahr ganz.",
            ["selbstbehalt-hoechstbetrag"],
        ),
    ],
    [
        (
            "Welche Franchisen kann ich wählen?",
            "Als erwachsene Person können Sie statt der ordentlichen Franchise von 300 Franken eine "
            "höhere wählen: 500, 1000, 1500, 2000 oder 2500 Franken. Mit einer höheren Franchise "
            "bezahlen Sie mehr selbst, dafür ist die Prämie tiefer. Der Höchstbetrag des "
            "Selbstbehalts bleibt bei 700 Franken.",
            ["wahlfranchisen"],
        ),
        (
            "Bis wann muss ich das melden?",
            "Eine Änderung gilt jeweils ab dem 1. Januar. Bei der CSS melden Sie eine tiefere "
            "Franchise bis zum letzten Arbeitstag im November, eine höhere bis zum letzten "
            "Arbeitstag im Dezember. Für 2027 heisst das: Senkung bis 30. November 2026, Erhöhung "
            "bis 31. Dezember 2026.",
            ["franchise-wechsel"],
        ),
    ],
    [
        (
            "Was kostet mich ein Spitalaufenthalt?",
            "Zusätzlich zu Franchise und Selbstbehalt bezahlen Sie einen Beitrag von 15 Franken pro "
            "Tag im Spital; der Austrittstag zählt nicht. Dieser Beitrag hat keine Obergrenze und "
            "wird nicht an die Franchise angerechnet. Kinder, junge Erwachsene in Ausbildung und "
            "Frauen bei Mutterschaft bezahlen ihn nicht.",
            ["spitalbeitrag"],
        ),
    ],
    [
        (
            "Wer bezahlt die Rechnung vom Arzt zuerst?",
            "Meistens geht die Rechnung einer Arztpraxis an Sie (Tiers garant). Sie bezahlen sie und "
            "reichen sie bei der Krankenversicherung ein, die den Betrag nach Abzug von Franchise und "
            "Selbstbehalt zurückerstattet. Bei Spitälern und Apotheken geht die Rechnung meist direkt "
            "an die Versicherung (Tiers payant), und Sie erhalten danach die Rechnung für Ihre "
            "Kostenbeteiligung. Bei der CSS reichen Sie Rechnungen in myCSS oder per Post ein.",
            ["rechnung-bezahlen-tiers-garant"],
        ),
    ],
    [
        (
            "Bin ich in den Ferien in Italien versichert?",
            "Ja, für medizinisch notwendige Behandlungen während eines vorübergehenden Aufenthalts. "
            "Mit der Europäischen Krankenversicherungskarte werden Sie in Italien behandelt wie die "
            "dort Versicherten. Die Kostenbeteiligung richtet sich nach den Regeln in Italien und wird "
            "meist vor Ort bezahlt; in der Schweiz fällt für diese Behandlung keine an.",
            ["leistungen-im-ausland"],
        ),
    ],
]

BILL_QUESTION = "Was muss ich von dieser Abrechnung selbst bezahlen?"
BILL_ANSWER = (
    "Von den 1'200 Franken dieser Abrechnung tragen Sie 570 Franken: 500 Franken Franchise und "
    "70 Franken Selbstbehalt. Die Krankenversicherung übernimmt 630 Franken. Mit der Konsultation "
    "und einem Teil der Laboruntersuchung ist Ihre Franchise für 2026 aufgebraucht; von den Kosten "
    "darüber bezahlen Sie 10 Prozent, bis der Selbstbehalt 700 Franken erreicht."
)
BILL_TEXT = (
    "Leistungsabrechnung Grundversicherung (ambulant). Konsultation 180.00, Laboruntersuchung 420.00, "
    "Röntgenaufnahme 600.00, Total 1'200.00. Franchise 500.00, Selbstbehalt 70.00, Vergütung 630.00. "
    "Ihr Anteil in dieser Abrechnung: CHF 570.00."
)


def enabled() -> bool:
    """Whether the mock entries are added: yes unless NO_MOCK_DB is set."""
    return os.environ.get("NO_MOCK_DB", "").strip().lower() in {"", "0", "false", "no"}


def _answer(text: str, cited: list[str]) -> Answer:
    entries = knowledge.entries()
    return Answer(
        text=text,
        type="answer",
        language="de",
        sources=pipeline._sources([entries[id] for id in cited if id in entries], "de"),
    )


def seed(engine: Engine) -> int:
    """Adds the mock users that are not there yet, with their chats; returns how many."""
    added = 0
    with Session(engine) as session:
        for n, (number, first, last) in enumerate(USERS):
            if session.exec(select(User).where(User.insurance_number == number)).first():
                continue
            user = User(
                insurance_number=number,
                first_name=first,
                last_name=last,
                email=f"{first.lower()}@example.ch",
                preferred_language="de",
                password_hash=password_hash.hash(PASSWORD),
            )
            session.add(user)
            session.flush()
            # Two conversations per user, then the statement of benefits: the most recent chat.
            chats = [CONVERSATIONS[n % len(CONVERSATIONS)], CONVERSATIONS[(n + 1) % len(CONVERSATIONS)]]
            for days_ago, turns in zip((9, 4), chats):
                chat = history.start_chat(session, user, str(uuid.uuid4()), turns[0][0], "de")
                for question, text, cited in turns:
                    history.save_exchange(
                        session, user, chat, question=question, input_type="text", language="de",
                        answer=_answer(text, cited),
                    )
                _backdate(session, chat, days_ago)
            if BILL.exists():
                chat = history.start_chat(session, user, str(uuid.uuid4()), BILL_QUESTION, "de")
                history.save_exchange(
                    session, user, chat, question=BILL_QUESTION, input_type="text", language="de",
                    answer=_answer(BILL_ANSWER, ["franchise", "selbstbehalt"]),
                    document_bytes=BILL.read_bytes(),
                    document_name=BILL.name,
                    document_type="application/pdf",
                    read=DocumentText(filename=BILL.name, kind="pdf", pages=1, text=BILL_TEXT, truncated=False),
                )
                _backdate(session, chat, 1)
            added += 1
        session.commit()
    if added:
        log.warning("added %d mock users with known passwords (mock_data.py); set NO_MOCK_DB=1 to leave them out", added)
    return added


def _backdate(session: Session, chat: Chat, days: int) -> None:
    """Moves a chat, its messages and documents back in time, so the chat list has dates to show."""
    shift = timedelta(days=days)
    chat.created_at -= shift
    chat.updated_at -= shift
    for message in session.exec(select(Message).where(Message.chat_id == chat.id)):
        message.created_at -= shift
    for document in session.exec(select(Document).where(Document.chat_id == chat.id)):
        document.created_at -= shift
    session.add(chat)
