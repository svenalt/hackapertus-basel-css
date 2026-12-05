"""Demo answers for CSS_APP_BACKEND=dummy: the scripted conversation of the design prototype.

Runs without speech recognition or a language model, so the frontend can be
shown and tested with nothing else running. A typed question gets the scripted
answer when it matches a script question exactly, else the fallback answer. A
spoken question is not transcribed: the n-th question of the conversation is
taken to be the n-th script question, so the demo plays the script in order.
An uploaded document is not read either; the answer says it arrived.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from schemas import Answer, DocumentText, Turn


@dataclass(frozen=True)
class ScriptItem:
    question: str
    answer: str
    hotline: bool = False  # hand over to the 24/7 medical advice line


DEMO_SCRIPT = [
    ScriptItem(
        "Ich habe seit gestern Halsschmerzen und leichtes Fieber. Was kann ich selbst tun?",
        "Das klingt nach einem typischen Infekt der oberen Atemwege. Was oft hilft:\n"
        "• viel trinken, zum Beispiel warmen Tee\n"
        "• Ruhe und genügend Schlaf\n"
        "• Lutschtabletten gegen das Kratzen im Hals\n\n"
        "Lassen Sie sich ärztlich beraten, wenn das Fieber länger als drei Tage dauert, über 39 °C "
        "steigt oder Sie Mühe beim Atmen oder Schlucken haben.",
        hotline=True,
    ),
    ScriptItem(
        "Darf ich dazu Ibuprofen nehmen?",
        "Für viele Erwachsene ist Ibuprofen bei Fieber und Schmerzen geeignet. Halten Sie sich an "
        "die Dosierung in der Packungsbeilage. Bei Magenproblemen, Asthma, in der Schwangerschaft "
        "oder wenn Sie weitere Medikamente nehmen, fragen Sie vorher in der Apotheke nach.",
    ),
    ScriptItem(
        "Wie lange bin ich ansteckend?",
        "Bei einer gewöhnlichen Erkältung sind Sie in den ersten Tagen am ansteckendsten. "
        "Häufiges Händewaschen und Abstand zu Risikopersonen helfen, andere zu schützen.",
    ),
]

FALLBACK_ANSWER = (
    "Danke für Ihre Frage. In diesem Prototyp steht hier eine Beispielantwort. Im fertigen "
    "Assistenten erscheint an dieser Stelle die Antwort auf Ihre Frage."
)


DOCUMENT_RECEIVED = "Dokument erhalten. Im Demo-Modus wird es nicht gelesen."
DOCUMENT_PLACEHOLDER = "(Platzhalter-Text: im Demo-Modus wird das Dokument nicht gelesen)"


def document(data: bytes, filename: str | None) -> DocumentText:
    """A placeholder for an uploaded document, which the demo does not read."""
    kind = "pdf" if b"%PDF-" in data[:1024] else "image"
    return DocumentText(filename=filename or None, kind=kind, pages=1, text=DOCUMENT_PLACEHOLDER, truncated=False)


def spoken_question(history: Sequence[Turn]) -> str:
    """The script question a recording stands for: the next one after the user's earlier turns."""
    asked = sum(turn.role == "user" for turn in history)
    return DEMO_SCRIPT[asked % len(DEMO_SCRIPT)].question


def answer(question: str, with_document: bool = False) -> Answer:
    """The scripted answer to an exact script question, else the fallback answer.

    The hotline item is the medical handover (type "refer", guardrail
    "medical_referral", as in the pipeline): the frontend offers the 24/7 medical
    advice line for it. With a document, the answer first says it arrived.
    """
    wanted = question.strip().casefold()
    item = next((item for item in DEMO_SCRIPT if item.question.casefold() == wanted), None)
    text, kind = (FALLBACK_ANSWER, "answer") if item is None else (item.answer, "refer" if item.hotline else "answer")
    if with_document:
        text = f"{DOCUMENT_RECEIVED} {text}"
    medical = item is not None and item.hotline
    return Answer(text=text, type=kind, language="de", guardrails=["medical_referral"] if medical else [])
