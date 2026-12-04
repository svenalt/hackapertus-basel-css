"""The answer sentence by sentence, for the phone call (POST /ask/stream).

pipeline.answer() waits for the whole JSON answer of the model and checks it as a
whole; with Apertus 70B on a shared gateway that is 10 to 60 seconds of silence.
Here the answer is read aloud while it is written: pipeline.answer() runs as for
/ask, with the short spoken format (prompts.spoken_answer_schema), and hands this
module the answer call's output after every chunk (on_text). A finished sentence
is released at once if pipeline.answer() will keep it as it is: the answer type
and the sources are known (they come before the text), and the sentence passes
the checks that would change it there (invented numbers, privacy.py, wording.py).
The first sentence that does not, and everything after it, waits for the end.

All rules stay in pipeline.answer(): when it is done, its answer settles what
follows. Where its text continues what was spoken, the rest is read too (a
follow-up question, the year of an amount); where it replaced the text (a check
on a later sentence), a fixed closing sentence ends the answer instead. For a
calculated bill, code writes the steps, so nothing is read before the end.
The final event carries the whole Answer, whose text is exactly what was spoken.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator, Sequence

import demo
import explanation
import knowledge
import pipeline
import privacy
import prompts
import wording
from schemas import Turn

# Said when pipeline.answer() replaced a text that had been partly spoken already.
STOPPED = {
    "de": "Genauere Angaben dazu kann ich Ihnen nicht zuverlässig machen. Bitte wenden Sie sich an das "
    "Kundenservice-Center der CSS.",
    "fr": "Je ne peux pas vous donner d'indications plus précises de manière fiable. Veuillez vous adresser au "
    "Centre de service-clientèle de la CSS.",
    "it": "Non posso darle indicazioni più precise in modo affidabile. La prego di rivolgersi al servizio clienti "
    "della CSS.",
    "en": "I cannot give you more precise information reliably. Please contact CSS customer service.",
}
STOPPED_RECOMMENDATION = {
    "de": "Eine persönliche Empfehlung kann ich Ihnen aber nicht geben. Für eine Beratung ist das "
    "Kundenservice-Center der CSS gerne für Sie da.",
    "fr": "Je ne peux cependant pas vous faire de recommandation personnelle. Le Centre de "
    "service-clientèle de la CSS vous conseille volontiers.",
    "it": "Non posso però darle una raccomandazione personale. Il servizio clienti della CSS la consiglia "
    "volentieri.",
    "en": "I cannot give you a personal recommendation, though. CSS customer service will gladly advise you.",
}


# --- Reading the JSON while it is written --------------------------------------------

_ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}


def partial_string(raw: str, name: str) -> tuple[str, bool] | None:
    """The value of the string field `name` as far as it is written, and whether it is complete.

    None while the field has not started. An escape cut off at the end waits for
    the next chunk.
    """
    start = re.search(rf'"{name}"\s*:\s*"', raw)
    if not start:
        return None
    out, i = [], start.end()
    while i < len(raw):
        char = raw[i]
        if char == '"':
            return "".join(out), True
        if char != "\\":
            out.append(char)
            i += 1
            continue
        if i + 1 >= len(raw):
            break
        code = raw[i + 1]
        if code == "u":
            digits = raw[i + 2 : i + 6]
            if len(digits) < 4:
                break
            out.append(chr(int(digits, 16)))
            i += 6
        else:
            out.append(_ESCAPES.get(code, code))
            i += 2
    return "".join(out), False


def partial_fields(raw: str) -> dict:
    """The fields before the text that are complete already: anliegen, antwortart, sprache, verwendete_quellen."""
    found: dict = {}
    for name in ("anliegen", "antwortart", "sprache"):
        value = partial_string(raw, name)
        if value and value[1]:
            found[name] = value[0]
    sources = re.search(r'"verwendete_quellen"\s*:\s*(\[[^\]]*\])', raw)
    if sources:
        try:
            found["verwendete_quellen"] = [label for label in json.loads(sources.group(1)) if isinstance(label, str)]
        except ValueError:
            pass
    return found


# --- Sentences ---------------------------------------------------------------------------

# Words with a full stop that do not end a sentence (text_prep.py speaks them out).
_ABBREVIATIONS = {
    "z", "b", "d", "h", "u", "a", "bzw", "ca", "inkl", "exkl", "evtl", "usw", "max", "min", "nr", "art", "abs",
    "lit", "fr", "sfr", "chf", "ziff", "bzw", "vgl", "ggf", "p", "ex", "env", "al", "let", "es", "ecc", "cpv",
    "lett", "e", "g", "i", "approx", "para", "st", "dr", "med",
}
_END = re.compile(r"[.!?…]+[\"»”']?(?=\s)")
_CLAUSE = re.compile(r"[,;:](?=\s)")
FIRST_CLAUSE_WORDS = 10  # the first piece may end at a comma once it has this many words


def _ends_sentence(text: str, end: int) -> bool:
    """Whether the punctuation that ends at `end` closes a sentence."""
    before = text[:end].rstrip(".!?…\"»”'")
    if text[end - 1] in "!?…":
        return True
    word = re.search(r"(\S+)$", before)
    if not word:
        return False
    token = word.group(1).lower().split(".")[-1]
    if token in _ABBREVIATIONS:
        return False
    if re.fullmatch(r"\d{1,2}", token):
        return False  # "am 1. Januar"
    return True


def split_sentences(text: str, complete: bool, first: bool) -> tuple[list[str], str]:
    """The finished sentences at the start of text, and the rest that is still being written.

    first: nothing is spoken yet, so the first piece may end at a comma once it is
    long enough; speech then starts a few words earlier.
    """
    sentences, start = [], 0
    for match in _END.finditer(text):
        if _ends_sentence(text, match.end()):
            sentences.append(text[start : match.end()].strip())
            start = match.end()
    rest = text[start:]
    if first and not sentences:
        for match in _CLAUSE.finditer(rest):
            if len(rest[: match.end()].split()) >= FIRST_CLAUSE_WORDS:
                sentences.append(rest[: match.end()].strip())
                rest = rest[match.end() :]
                break
    if complete and rest.strip():
        sentences.append(rest.strip())
        rest = ""
    return [sentence for sentence in sentences if sentence], rest


# --- One answer ---------------------------------------------------------------------------


def sentence_event(text: str, language: str | None) -> dict:
    """One sentence to speak, with its language (that of the question, for the voice)."""
    return {"type": "sentence", "text": text, "language": language}


class _Reader:
    """Reads the answer call's output as it grows and releases the sentences that may be spoken."""

    def __init__(self, question: str, history: Sequence[Turn], queue: asyncio.Queue, language: str | None = None):
        self.said = "\n".join([turn.text for turn in history] + [question])
        self.queue = queue
        self.language = language  # the answer's, once the model has written it
        self.raw = ""
        self.released = 0  # characters of the text field handed on or held back for good
        self.spoken: list[str] = []
        self.closed = False  # nothing more of this call is spoken before the end

    def read(self, raw: str, calculated: bool) -> None:
        if self.closed:
            return
        if len(raw) < len(self.raw):
            # A new answer call: the rewrite without invented numbers, or the second attempt.
            if self.spoken:
                self.closed = True
                return
            self.released = 0
        self.raw = raw
        if calculated:
            return  # code writes the calculation steps; the model's text may be dropped
        fields = partial_fields(raw)
        if fields.get("anliegen") in prompts.MEDICAL:
            self.closed = True  # the fixed handover follows
            return
        if "antwortart" not in fields or "verwendete_quellen" not in fields:
            return
        kind = prompts.ANSWER_TYPES.get(fields["antwortart"], "answer")
        self.language = fields.get("sprache") or self.language
        if kind == "answer" and not any(label in knowledge.entries() for label in fields["verwendete_quellen"]):
            self.closed = True  # no source: replaced by the handover
            return
        text = partial_string(raw, "text")
        if text is None:
            return
        sentences, rest = split_sentences(text[0][self.released :], complete=text[1], first=not self.spoken)
        for sentence in sentences:
            if not self._kept(sentence, kind):
                self.closed = True
                return
            self.spoken.append(sentence)
            self.queue.put_nowait((sentence, self.language))
        self.released = len(text[0]) - len(rest)

    def _kept(self, sentence: str, kind: str) -> bool:
        """Whether pipeline.answer() will keep this sentence as it is."""
        return not (
            explanation.MARKER in sentence
            or pipeline._optional(sentence) is None
            or pipeline._invented_numbers(sentence, self.said, None)
            or privacy.without_requests(sentence)[1]
            or wording.findings(sentence, personal=kind == "refuse")
        )


def rest_after(text: str, spoken: str) -> str | None:
    """What text says after the words of spoken, or None if it does not begin with them.

    Spaces and line breaks do not count: the spoken sentences were joined with one space.
    """
    i = 0
    for char in spoken:
        if char.isspace():
            continue
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text) or text[i] != char:
            return None
        i += 1
    return text[i:]


async def answer_stream(
    question: str,
    language: str | None,
    session_id: str | None,
    history: Sequence[Turn] = (),
) -> AsyncIterator[dict]:
    """Events {"type": "sentence", "text"} as the answer is written, then {"type": "final", "answer"}."""
    if pipeline.backend() == "dummy":
        result = demo.answer(question, with_document=False)
        for sentence in split_sentences(result.text, complete=True, first=False)[0]:
            yield sentence_event(sentence, result.language)
        yield {"type": "final", "answer": result}
        return

    queue: asyncio.Queue = asyncio.Queue()
    reader = _Reader(question, history, queue, language)
    task = asyncio.create_task(
        pipeline.answer(question, language, session_id, history, spoken=True, on_text=reader.read)
    )
    task.add_done_callback(lambda _: queue.put_nowait(None))
    try:
        while (item := await queue.get()) is not None:
            yield sentence_event(*item)
        result = await task
    finally:
        if not task.done():
            task.cancel()

    spoken = " ".join(reader.spoken)
    rest = rest_after(result.text, spoken)
    if rest is None:
        # The checks of pipeline.answer() replaced the text after the first sentences were spoken.
        closing = (STOPPED_RECOMMENDATION if result.type == "refuse" else STOPPED).get(result.language, STOPPED["de"])
        rest = closing
        result = result.model_copy(update={"text": f"{spoken} {closing}"})
    for sentence in split_sentences(rest, complete=True, first=False)[0]:
        yield sentence_event(sentence, result.language)
    yield {"type": "final", "answer": result}
