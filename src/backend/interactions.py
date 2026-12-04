"""Interaction records: what a later improvement of the voicebot can learn from.

One line per answer and one per rating, appended to a file per day in
INTERACTION_LOG_DIR (JSON Lines). Without that variable nothing is written: the
API keeps no data unless the operator switches this on.

What a line of an answer holds is what the voicebot did, not what was said: the
type of the answer, the topic the scope step sorted the question into, the
checks in code that stepped in, the ids of the cited knowledge base entries,
languages, timings, and the version of prompts, knowledge base and models that
produced it. It holds no text of the question, the answer or a document. That
is enough to see where the voicebot fails (topics that are handed over, sources
whose answers are rated down, a version that does worse than the one before),
and not enough to read a conversation.

A rating (POST /feedback) names the answer by its turn_id. Its comment is the
only text of a person that is kept: the person wrote it to be read, and redact()
takes out numbers and addresses that identify someone before it is written.

Keeping the questions themselves, which new test cases and knowledge base
entries would be written from, needs the person's consent and a decision of
the insurer. It is not built; README.md describes the three levels.

The file is the store of the prototype. Each line is written with one append,
so several API processes can share a folder; an operator would put a database
or an event stream in its place.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

import knowledge
from schemas import AskResponse, Feedback

log = logging.getLogger(__name__)

REMOVED = "[removed]"

# What identifies a person in a comment: an e-mail address, and any run of six or
# more digits, whatever separates them. That covers insurance numbers (100.000.001),
# AHV numbers (756.1234.5678.97), phone numbers and dates of birth, and also takes
# an amount of six digits or more with it. Names and street addresses stay: the
# rating form asks the person not to write them.
_IDENTIFYING = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\+?\d(?:[\s.'’/-]{0,2}\d){5,}")


def redact(comment: str | None) -> str | None:
    """The comment without e-mail addresses and long numbers; None if nothing is left."""
    cleaned = " ".join(_IDENTIFYING.sub(REMOVED, comment or "").split())
    return cleaned or None


@cache
def _prompts_hash() -> str:
    return hashlib.sha256((Path(__file__).parent / "prompts.py").read_bytes()).hexdigest()[:12]


def version() -> dict[str, str | None]:
    """What produced an answer: prompts, knowledge base and models.

    Two answers with the same values came from the same voicebot, so ratings can be
    compared between versions. APP_VERSION is for the operator, e.g. the commit of the image.
    """
    return {
        "prompts": _prompts_hash(),
        "knowledge_base": hashlib.sha256(knowledge.render().encode()).hexdigest()[:12],
        "model": os.environ.get("LLM_NAME"),
        "model_small": os.environ.get("LLM_NAME_SMALL"),
        "backend": os.environ.get("CSS_APP_BACKEND"),
        "app": os.environ.get("APP_VERSION"),
    }


def _write(event: str, fields: dict) -> None:
    directory = os.environ.get("INTERACTION_LOG_DIR")
    if not directory:
        return
    now = datetime.now(UTC)
    line = json.dumps({"event": event, "time": now.isoformat(timespec="seconds"), **fields}, ensure_ascii=False)
    try:
        folder = Path(directory)
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / f"{now:%Y-%m-%d}.jsonl", "a", encoding="utf-8") as file:
            file.write(line + "\n")
    except OSError:
        # A full disk or a missing permission must not cost the person the answer.
        log.exception("interaction record not written")


def record_turn(response: AskResponse, app_language: str, session_id: str | None, earlier_turns: int) -> None:
    answer = response.answer
    _write(
        "turn",
        {
            "turn_id": response.turn_id,
            "session_id": session_id,
            "app_language": app_language,
            "language": answer.language,
            "input_type": response.input_type,
            "document": response.document.kind if response.document else None,
            "earlier_turns": earlier_turns,
            "type": answer.type,
            "topic": answer.topic,
            "guardrails": list(answer.guardrails),
            "sources": [source.id for source in answer.sources if source.id],
            "calculation": answer.calculation is not None,
            "timings": response.timings,
            "version": version(),
        },
    )


def record_feedback(feedback: Feedback) -> None:
    _write(
        "feedback",
        {
            "turn_id": feedback.turn_id,
            "rating": feedback.rating,
            "reason": feedback.reason,
            "comment": redact(feedback.comment),
        },
    )
