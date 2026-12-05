"""Processing steps behind POST /ask: speech to text, then question to sourced answer.

app.py only relies on the signatures. Blocking code such as faster-whisper or a
synchronous HTTP client belongs in fastapi.concurrency.run_in_threadpool so it
does not stall other requests.

answer() uses Apertus with JSON-schema output (prompts.py). When the question
contains digits, a first call copies the amounts of a bill, and calculator.py
splits it; the model never does the arithmetic, and it does not explain it
either: explanation.py writes the steps from the calculator's result, because
the model's own reasoning around correct amounts was often wrong. A deductible
that the ordinance does not provide (CHF 250) is not calculated with: the person
is asked for the one on the policy. Then a second call decides the behaviour and writes the
answer from the knowledge base (knowledge.py). It cites knowledge base entries by label; only labels that
exist become sources, and a factual answer without any source turns into a
handover.

When the question speaks of a document that was sent ("im Anhang") and none came
with it, a short call before all of that settles whether the person expects the
voicebot to have it. If so, the reply is the fixed request to send it.

A statement of benefits that came with the question already prints what the
person and the insurer pay. statement.py reads those amounts without a model,
and the calculator only repeats the split from them.

Every amount in the answer must occur in the question, the knowledge base or the
calculation. Apertus invented examples in test runs ("Franchise von 250
Franken"), so an answer with such a number is written once more, and replaced
by a fixed text if the second draft still has one.

No answer may recommend a deductible, an insurance model or an insurer.
wording.py checks the text for that, and a text with a finding is replaced by
the fixed neutral text for a request for a recommendation.

A question that no knowledge base entry covers gets no answer call either: a
short call sorts the question by topic, given the titles of the entries
(prompts.SCOPE_SYSTEM), and for a topic outside them the reply is the fixed
handover. Apertus answered such questions from what it knows by itself, and
wrongly ("Das Telmed-Modell bietet oft einen Prämienrabatt bei höherer
Franchise").

No answer may ask the person for personal data. privacy.py finds such
questions; they are taken out of the text, and a clarifying question that only
asked for personal data becomes a handover.

Each of these checks that changes the model's answer is named in
Answer.guardrails, so the evaluation can count them against its own judge.

answer() can hand on the text while the model writes it (preview, used by POST
/ask/stream): whole sentences only, each after the checks that work per
sentence. The answer that comes back stays the valid one; _Preview says when
it differs from what was handed on.

The calls to the language model (gateway or Claude, JSON checked against a
schema) are in llm.py.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from collections.abc import Callable, Sequence
from datetime import date
from decimal import Decimal

import httpx

import combine
import explanation
import knowledge
import privacy
import prompts
import statement
import wording
from calculator import DEDUCTIBLES_ADULT, DEDUCTIBLES_CHILD, CostShare, cost_share
from schemas import Answer, Calculation, DocumentText, Guardrail, Source, Transcript, Turn

# The language model calls live in llm.py. These names stay here because app.py,
# the eval scripts and the tests use them through pipeline (the tests replace
# pipeline._chat_json with a fake model).
from llm import BACKENDS, LLMError, backend  # noqa: E402, F401
from llm import chat_json as _chat_json  # noqa: E402
from llm import fields_as_text as _fields_as_text  # noqa: E402, F401

log = logging.getLogger(__name__)


class InvalidAudio(Exception):
    """The audio itself is the problem (undecodable, empty), not the service."""


async def transcribe(
    audio: bytes, filename: str, content_type: str | None, language: str | None
) -> Transcript:
    """Speech to text.

    With STT_URL set, the audio goes to the STT service in src/stt
    (POST /transcribe). Without it, a placeholder transcript comes back so the
    frontend can be built before speech recognition is wired in.
    """
    stt_url = os.environ.get("STT_URL")
    if not stt_url:
        return Transcript(text="(Platzhalter-Transkript: STT_URL ist nicht gesetzt)", language=language)

    async with httpx.AsyncClient(timeout=180) as client:
        response = await client.post(
            f"{stt_url.rstrip('/')}/transcribe",
            files={"file": (filename, audio, content_type or "application/octet-stream")},
            data={"language": language} if language else {},
        )
    if response.status_code == 422:
        raise InvalidAudio(response.json().get("detail", response.text))
    response.raise_for_status()
    result = response.json()
    return Transcript(text=result["text"], language=result.get("language"))




def _normalise_digits(text: str) -> str:
    """1'370, 1’370, 1 370 and 1,370 become 1370, so amounts compare as plain digits.

    Not after decimals: in the row "180.00 180.00" of a statement the space
    separates two columns. Read as one number, neither amount was known to the
    check against invented numbers, and an answer that named them was dropped.

    The comma is the English way, and how speech recognition writes "one thousand
    francs" said in English: 1,000. It counts only between groups of exactly three
    digits, so 1370,50 keeps its decimals. Read as 1.0, the bill was not among the
    person's own amounts and nothing was calculated.
    """
    text = re.sub(r"(?<![\d.,'’])\d{1,3}(?:,\d{3})+(?![\d])", lambda found: found.group().replace(",", ""), text)
    return re.sub(r"(?<=\d)(?<![.,]\d)(?<![.,]\d\d)['’\u202f\u00a0 ](?=\d{3})", "", text)


def _numbers_in(text: str) -> set[Decimal]:
    """All numbers in the text, without dates such as 31.12.2026: a date is not an amount."""
    text = re.sub(r"\b(0?[1-9]|[12]\d|3[01])\.(0?[1-9]|1[0-2])\.(\d{4}|\d{2})?(?!\d)", " ", _normalise_digits(text))
    return {Decimal(number.replace(",", ".")) for number in re.findall(r"\d+(?:[.,]\d+)?", text)}


def _invented_numbers(text: str, question: str, bill: tuple[CostShare, list[str]] | None) -> list[str]:
    """Numbers of 10 or more in the answer that the question, knowledge base and calculation do not contain."""
    known = _numbers_in(question) | _numbers_in(knowledge.corpus()) | {Decimal(date.today().year)}
    if bill:
        known |= _numbers_in(prompts.calculation_block(*bill))
    return sorted(f"{number:f}" for number in _numbers_in(text) if number >= 10 and number not in known)


def _impossible_deductible(numbers: dict, own: str) -> Decimal | None:
    """The deductible the person named, if the ordinance provides no such one, else None.

    Adults have 300, 500, 1000, 1500, 2000 or 2500 francs, children 0 to 600 in
    steps of 100 (calculator.py). Without a word on the age, the adult levels
    apply. The amount must occur in own, the person's own words, next to a word
    for the deductible, so that a bill amount the model mislabelled is not
    rejected. A document does not count: a statement shows the part of a bill
    that went to the deductible ("Franchise -150.00"), and both models took
    that for its level.
    """
    if numbers.get("franchise_chf") is None or not re.search(r"franchi|deductible", own, re.IGNORECASE):
        return None
    deductible = Decimal(str(numbers["franchise_chf"]))
    levels = DEDUCTIBLES_CHILD if numbers.get("kind") is True else DEDUCTIBLES_ADULT
    return deductible if deductible in _numbers_in(own) and deductible not in levels else None


def _by_id(ids: Sequence[str]) -> list[knowledge.Entry]:
    """The knowledge base entries with these ids, for the fixed texts that rest on them."""
    entries = knowledge.entries()
    return [entries[entry_id] for entry_id in ids if entry_id in entries]


def _sources(entries: Sequence[knowledge.Entry], language: str) -> list[Source]:
    return [
        Source(
            id=entry.id,
            title=f"{entry.title} ({entry.source})",
            topic=entry.title,
            publisher=entry.publisher(language),
            url=entry.url_for(language),
            excerpt=entry.excerpt(),
        )
        for entry in entries
    ]


def _handover_sources(cited: Sequence[knowledge.Entry]) -> list[knowledge.Entry]:
    """The sources of a handover the model wrote: the contact entry, then the channels it cited.

    The model names the contact in the text of a handover but cited other entries for it
    (unpaid bills for a request to look up a bill). Entries that are not a channel are left
    out. Without the contact entry in the knowledge base, the model's sources stay.
    """
    contact = _by_id(prompts.HANDOVER_SOURCES[:1])
    channels = [entry for entry in cited if entry.id in prompts.HANDOVER_SOURCES[1:]]
    return (contact + channels)[:3] if contact else list(cited)


def _source_sentence(cited: Sequence[knowledge.Entry], language: str) -> str:
    """The sentence that names the sources of an answer: who publishes the pages it links to."""
    names = list(dict.fromkeys(entry.publisher(language) for entry in cited))
    one, several, joiner = prompts.SOURCE_SENTENCE.get(language, prompts.SOURCE_SENTENCE["de"])
    if len(names) == 1:
        return f"{one} {names[0]}."
    return f"{several} {', '.join(names[:-1])} {joiner} {names[-1]}."


def _split_bill(numbers: dict, given: str, own: str) -> tuple[CostShare, list[str]] | None:
    """The cost share when the person names a bill and a deductible, else None.

    An amount counts only if it occurs in given, what the person said or showed
    in a document: the small model sometimes invents a deductible or writes 0
    for a missing one. The level of the deductible and what was paid before
    must be in own, the person's own words: on a statement, the amount next to
    "Franchise" is the part of that bill that went to the deductible, not its
    level, and the amounts for the year include the statement itself. So only
    the bill amount may come from a document.
    """
    stated = _numbers_in(given)
    amounts = {
        field: Decimal(str(numbers[field]))
        for field in prompts.NUMBER_FIELDS
        if numbers.get(field) is not None and Decimal(str(numbers[field])) in stated
    }
    said = _numbers_in(own)
    amounts = {field: amount for field, amount in amounts.items() if field == "rechnung_chf" or amount in said}
    child = numbers.get("kind") is True
    invoice, deductible = amounts.get("rechnung_chf"), amounts.get("franchise_chf")
    if not invoice or deductible is None or (deductible == 0 and not child):
        return None
    # Only a deductible the ordinance provides. A question that names one amount ("Stimmt
    # das, dass die Versicherung 630 Franken zahlt?") was copied as both the bill and the
    # deductible, and the answer said the whole bill stays within a deductible of 630.
    if deductible not in (DEDUCTIBLES_CHILD if child else DEDUCTIBLES_ADULT):
        return None
    deductible_paid = amounts.get("franchise_bereits_angerechnet_chf", Decimal(0))
    copay_paid = amounts.get("selbstbehalt_bereits_bezahlt_chf", Decimal(0))
    assumptions = []
    if not deductible_paid and not copay_paid:
        assumptions.append("nothing_paid_before")
    if numbers.get("kind") is None:
        assumptions.append("adult")
    return cost_share(invoice, deductible, deductible_paid, copay_paid, child=child), assumptions


_NO = re.compile(r"\b(?:nein|nei|nö|stimmt nicht|falsch|non|no|not|wrong|sbagliato)\b", re.IGNORECASE)


def _amount(value: Decimal) -> str:
    """245.30 or 300, as the fixed questions name an amount."""
    return f"{value:.0f}" if value == value.to_integral_value() else f"{value:.2f}"


def _marked_numbers(text: str) -> set[Decimal]:
    """The numbers the reading of a photo marked as uncertain ("245.30[?]"), if it marks any: documents.READ_SYSTEM no longer asks for it."""
    return {n for match in re.finditer(r"(\d[\d'’ .,]*)\s*\[\?\]", text) for n in _numbers_in(match.group(1))}


def _asked_to_confirm(history: Sequence[Turn]) -> bool:
    """Whether the voicebot's last turn was one of the fixed questions about an amount on the document."""
    if not history or history[-1].role != "assistant":
        return False
    templates = [*prompts.CONFIRM_DOCUMENT_AMOUNT.values(), *prompts.CONFLICTING_DOCUMENT_AMOUNT.values()]
    return any(history[-1].text.startswith(template.split("{")[0]) for template in templates)


def _confirm_document_amount(
    numbers: dict, own: str, document: str, history: Sequence[Turn], question: str, language: str
) -> Answer | str | None:
    """The question to confirm an amount from the document, before the calculation uses it.

    For the bill amount and the deductible: one the reading of a photo is unsure
    of (the model's "unsicher", or a [?] after it on the document), or a bill
    amount the person names differently from the document. Both are asked once:
    the answer to the question settles it, and "nein" without a new amount
    returns "rejected". None when nothing needs asking.
    """
    if _asked_to_confirm(history):
        return "rejected" if _NO.search(question) and not re.search(r"\d", question) else None
    on_document, spoken = _numbers_in(document), _numbers_in(own)
    flagged, marked = set(numbers.get("unsicher") or []), _marked_numbers(document)
    names = prompts.DOCUMENT_AMOUNT_NAMES.get(language, prompts.DOCUMENT_AMOUNT_NAMES["de"])
    for field in ("rechnung_chf", "franchise_chf"):
        if numbers.get(field) is None:
            continue
        value = Decimal(str(numbers[field]))
        if value in spoken or value not in on_document:
            continue  # the person said it, or it is not from the document
        if field in flagged or value in marked:
            text = prompts.CONFIRM_DOCUMENT_AMOUNT.get(language, prompts.CONFIRM_DOCUMENT_AMOUNT["de"])
            return Answer(
                text=text.format(what=names[field], amount=_amount(value)),
                type="clarify",
                language=language,
                uncertainty=prompts.DEFAULT_UNCERTAINTY[language],
                guardrails=["uncertain_document_amount"],
            )
    said, printed = numbers.get("rechnung_chf"), numbers.get("rechnung_laut_dokument_chf")
    if said is not None and printed is not None:
        said, printed = Decimal(str(said)), Decimal(str(printed))
        if said != printed and said in spoken and printed in on_document:
            text = prompts.CONFLICTING_DOCUMENT_AMOUNT.get(language, prompts.CONFLICTING_DOCUMENT_AMOUNT["de"])
            return Answer(
                text=text.format(document=_amount(printed), said=_amount(said)),
                type="clarify",
                language=language,
                uncertainty=prompts.DEFAULT_UNCERTAINTY[language],
                guardrails=["conflicting_document_amount"],
            )
    return None


def _numbers_model(stated: Sequence[str], document: str | None) -> str:
    """The model that copies the amounts out of what the person said.

    LLM_NAME_SMALL for a first question without a document, if it is set; LLM_NAME
    otherwise. On 66 such questions Apertus 8B led to the same result as 70B in
    every case, in about a second instead of 4 to 10. In follow-up turns it was
    worse: it did not take a bare "500" as the reply to the question about the
    deductible, and lost the bill amount when the person corrected the deductible.
    eval_small_model.py repeats the comparison.
    """
    large = os.environ.get("LLM_NAME", "apertus-v1-5-70b")
    if len(stated) == 1 and not document:
        return os.environ.get("LLM_NAME_SMALL") or large
    return large


def _mentions(text: str, amount: Decimal) -> bool:
    """Whether the text names the amount, written as 1370, 1'370, 1 370 or 1370.50."""
    digits = _normalise_digits(text)
    whole = amount == amount.to_integral_value()
    forms = {f"{amount:.0f}"} if whole else {f"{amount:.2f}", f"{amount:.2f}".replace(".", ",")}
    return any(re.search(rf"(?<![\d.,]){re.escape(form)}(?![\d]|[.,]\d)", digits) for form in forms)


# Frequent short words of each language. Enough to tell which of the four a question is
# in; Swiss German shares "ich", "und", "was", "mit" with German.
_COMMON_WORDS = {
    language: frozenset(words.split())
    for language, words in {
        "de": "ich und der die das was ist nicht mit soll habe ha isch nid seit sit zum oder mein meine kann wie wenn",
        "fr": "je j ai est que quel quelle les des une mes mon pour dois puis avec pas depuis suis faire contre chez et",
        "it": "ho il che devo sono della dal del gli una per non mio mia posso cosa fare quale contro di da",
        "en": "i the have what should my is do for which can take and with been since to of it",
    }.items()
}


def _language_of(text: str) -> str | None:
    """The language of the text if its common words settle it, else None.

    For a medical question the model answered in German and reported "de" whatever
    the language of the question, so the fixed handover does not rely on it.
    """
    words = re.findall(r"[^\W\d_]+", text.lower())
    hits = sorted(
        ((sum(word in common for word in words), language) for language, common in _COMMON_WORDS.items()), reverse=True
    )
    (best, language), (second, _) = hits[0], hits[1]
    return language if best >= 2 and best > second else None


_MEDICAL_CONCERN = re.compile(r'"anliegen"\s*:\s*"(' + "|".join(prompts.MEDICAL) + ')"')


def _medical_concern(text: str) -> prompts.MedicalConcern | None:
    """The answer as far as it is used, once its first field says the person wants medical advice.

    The reply to that is fixed, so the answer call ends here instead of waiting
    10 to 20 seconds for a text that is dropped.
    """
    found = _MEDICAL_CONCERN.search(text)
    return prompts.MedicalConcern(anliegen=found.group(1)) if found else None


_BEFORE_TEXT = re.compile(r'^\s*(\{.*?),\s*"text"\s*:', re.DOTALL)


def _fields_before_text(text: str) -> dict | None:
    """The fields of the answer that come before "text", once the stream has reached it.

    The gateway emits the fields in alphabetical order (prompts.py), so these are
    anliegen, antwortart, naechster_schritt, rueckfrage and sprache.
    """
    found = _BEFORE_TEXT.match(text)
    if not found:
        return None
    try:
        fields = json.loads(found.group(1) + "}")
    except ValueError:
        return None
    return fields if isinstance(fields, dict) and fields.get("antwortart") in prompts.ANSWER_TYPES else None


_TEXT_VALUE = re.compile(r'\s*"((?:[^"\\]|\\.)*)("?)', re.DOTALL)


def _text_so_far(so_far: str) -> tuple[str, bool] | None:
    """The value of "text" as far as the stream has written it, and whether it is complete.

    None before the value starts, when it is not a string (null), and while it
    ends in the middle of an escape sequence.
    """
    before = _BEFORE_TEXT.match(so_far)
    value = _TEXT_VALUE.match(so_far, before.end()) if before else None
    if not value:
        return None
    raw, complete = value.group(1), bool(value.group(2))
    if not complete:
        raw = re.sub(r"\\u[0-9a-fA-F]{0,3}$", "", raw)  # a \uXXXX that is not all there yet
    try:
        return json.loads(f'"{raw}"', strict=False), complete
    except ValueError:
        return None


# Where the checks split a text into sentences (privacy.py, wording.py). The full stop
# of a date ("ab dem 1. Januar") ends no sentence; while the text is still being written,
# a full stop after a number waits for the next word, so a date is not cut in two.
_SENTENCE_END = re.compile(r"(?<=[.!?])(?<!\d\.)\s+|(?<=\d\.)\s+(?=\S+[\s.,;:!?])(?!(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)\b)")


class _Preview:
    """Hands on the text of the answer while the model still writes it, for POST /ask/stream.

    Only whole sentences, and each only after the checks that work per sentence:
    no number from nowhere, no question for personal data, no recommendation.
    The first sentence that fails ends the preview, and so does a text that does
    not continue what was handed on (the second attempt of _chat_json). The
    finished answer then differs from the preview and takes its place in the app.

    Nothing is handed on of a reply to a request for a recommendation: the check
    for a tendency drawn from the person's situation reads the whole text, and
    it replaced half of those replies. What is only known after the text (the
    sources the model names, its sentence on uncertainty) is checked on the
    finished answer as before, which then also takes the place of the preview.
    """

    def __init__(self, send: Callable[[str, str | None], None], known: str, language: str | None = None) -> None:
        self.send = send
        self.known = known  # where a number may come from, next to the knowledge base
        self.language = language  # of the question, if its words settle it; else the model's field
        self.sent = ""
        self.ended = False

    def feed(self, so_far: str) -> None:
        """Hands on the sentences that so_far completes."""
        if self.ended:
            return
        fields = _fields_before_text(so_far)
        if not fields:
            return
        if prompts.ANSWER_TYPES[fields["antwortart"]] == "refuse" or wording.findings(
            _optional(fields.get("naechster_schritt")) or "", personal=False
        ):
            self.ended = True
            return
        value = _text_so_far(so_far)
        if value is None:
            return
        text, complete = value[0].lstrip(), value[1]
        if not text.startswith(self.sent):
            self.ended = True
            return
        if complete:
            end = len(text.rstrip())
        else:
            # Up to the last full stop that white space follows; the white space goes with the next sentence.
            end = max((gap.start() for gap in _SENTENCE_END.finditer(text)), default=0)
        new = text[len(self.sent) : end]
        if not new.strip():
            return
        for sentence in _SENTENCE_END.split(new):
            if (
                explanation.MARKER in sentence
                or (_optional(sentence) is None and sentence.strip())
                or _invented_numbers(sentence, self.known, None)
                or privacy.requests(sentence)
                or wording.findings(sentence, personal=False)
            ):
                self.ended = True
                return
        self.sent = text[:end]
        self.send(new, self.language or fields.get("sprache"))


def _question_asked(history: Sequence[Turn]) -> str | None:
    """The voicebot's last turn if it asked the person something, for the number extraction.

    Only a question: after the calculation steps ("Ihre Franchise ist damit für
    dieses Jahr aufgebraucht"), the model took the deductible as already paid and
    the next turn got a different calculation of the same bill.
    """
    if history and history[-1].role == "assistant" and history[-1].text.rstrip().endswith("?"):
        return history[-1].text
    return None


def _heard(steps: str, history: Sequence[Turn]) -> bool:
    """Whether the voicebot has read out these calculation steps earlier in the conversation."""
    return any(steps in turn.text for turn in history if turn.role == "assistant")


def _optional(value: str | None) -> str | None:
    """None for empty strings and for the word "null", which the model sometimes writes."""
    if value is None or value.strip().strip(".").lower() in {"", "null", "none", "-"}:
        return None
    return value.strip()


def _impossible_reply(numbers: dict, impossible: Decimal, question: str, language: str | None, session_id: str | None) -> Answer:
    """The fixed reply to a deductible that does not exist: it names the ones there are."""
    # No answer call: the reply is fixed, so it comes after one short model call.
    child = numbers.get("kind") is True
    # A reply of digits only ("250") shows no language; the app language decides.
    lang = (numbers.get("sprache") if re.search(r"[^\W\d_]{3}", question) else None) or language or "de"
    cited = _by_id(prompts.IMPOSSIBLE_DEDUCTIBLE_SOURCES[: 3 if child else 2])
    log.info("session %s: deductible of %s does not exist, asking for it", session_id or "-", impossible)
    return Answer(
        text=prompts.impossible_deductible(
            lang,
            f"{impossible.normalize():f}",  # 250, not 250.0
            [f"{level:f}" for level in (DEDUCTIBLES_CHILD if child else DEDUCTIBLES_ADULT)],
            child,
            numbers.get("kind") is not None,
            max((entry.stand for entry in cited), default=date.today().year),
        ),
        type="clarify",
        language=lang,
        sources=_sources(cited, lang),
        uncertainty=prompts.DEFAULT_UNCERTAINTY[lang],
        guardrails=["impossible_deductible"],
    )


def _person_of(numbers: dict, own: str) -> combine.Person:
    """What the person said about their year, from the number extraction: only amounts in their own words."""
    said = _numbers_in(own)

    def amount(field: str) -> Decimal | None:
        value = numbers.get(field)
        return Decimal(str(value)) if value is not None and Decimal(str(value)) in said else None

    child = numbers.get("kind")
    deductible = amount("franchise_chf")
    if deductible is not None and deductible not in (DEDUCTIBLES_CHILD if child else DEDUCTIBLES_ADULT):
        deductible = None
    return combine.Person(
        deductible=deductible,
        deductible_paid=amount("franchise_bereits_angerechnet_chf"),
        copay_paid=amount("selbstbehalt_bereits_bezahlt_chf"),
        child=child if isinstance(child, bool) else None,
    )


def _labelled(documents: Sequence[DocumentText | str]) -> str:
    """The texts of several documents for the answer prompt, each under its number and name."""
    blocks = []
    for number, document in enumerate(documents, start=1):
        name = document.filename if isinstance(document, DocumentText) and document.filename else None
        text = document.text if isinstance(document, DocumentText) else document
        blocks.append(f"--- Dokument {number} von {len(documents)}{f' ({name})' if name else ''} ---\n{text}")
    return "\n\n".join(blocks)


async def _several_documents(
    documents: Sequence[DocumentText | str],
    stated: list[str],
    own: str,
    history: Sequence[Turn],
    question: str,
    language: str | None,
    session_id: str | None,
) -> Answer | combine.Combined | None:
    """Each document read on its own, then combined (combine.py).

    A statement is read in code (statement.py); another document goes to the number
    extraction with the person's words, one call per document, all at once. Its bill
    amount counts only if it is printed on that document. A fixed reply comes back
    instead when a deductible the person names does not exist, or an amount read
    off a photo needs confirming, as for one document. None when nothing can be
    calculated.
    """
    texts = [document.text if isinstance(document, DocumentText) else document for document in documents]
    printed = [statement.read(text) for text in texts]
    asked = _question_asked(history)
    model = os.environ.get("LLM_NAME", "apertus-v1-5-70b")

    async def numbers_of(document: DocumentText | str, text: str, read: statement.Statement | None) -> dict | None:
        if read or not re.search(r"\d", text):
            return None
        try:
            return await _chat_json(
                prompts.NUMBERS_SYSTEM + prompts.NUMBERS_DOCUMENT_SYSTEM,
                prompts.numbers_user(stated, asked, document),
                prompts.NUMBERS_DOCUMENT_SCHEMA,
                "zahlen",
                max_tokens=250,
                model=model,
            )
        except LLMError:
            log.exception("number extraction of a document failed, it is not calculated with")
            return None

    found = await asyncio.gather(*(numbers_of(d, t, r) for d, t, r in zip(documents, texts, printed, strict=True)))
    items, person = [], combine.Person()
    for text, read, numbers in zip(texts, printed, found, strict=True):
        if read:
            items.append(combine.Item(printed=read))
            continue
        if numbers is None:
            items.append(combine.Item())
            continue
        impossible = _impossible_deductible(numbers, own)
        if impossible is not None:
            return _impossible_reply(numbers, impossible, question, language, session_id)
        lang = (numbers.get("sprache") if re.search(r"[^\W\d_]{3}", question) else None) or language or "de"
        # Only the uncertain reading is asked about: an amount the person names may be another document's.
        confirm = _confirm_document_amount(
            {**numbers, "rechnung_laut_dokument_chf": None}, own, text, history, question, lang
        )
        if isinstance(confirm, Answer):
            log.info("session %s: an amount on a document is uncertain, asking", session_id or "-")
            return confirm
        on_document = _numbers_in(text)
        invoice = next(
            (
                Decimal(str(numbers[field]))
                for field in ("rechnung_laut_dokument_chf", "rechnung_chf")
                if numbers.get(field) is not None and Decimal(str(numbers[field])) in on_document
            ),
            None,
        )
        items.append(combine.Item(invoice=None if confirm == "rejected" else invoice or None))
        if person == combine.Person():
            person = _person_of(numbers, own)
    combined = combine.combine(items, person)
    log.info(
        "session %s: %d documents, %s",
        session_id or "-",
        len(documents),
        "combined: " + ", ".join(line.kind for line in combined.lines) if combined else "nothing to calculate",
    )
    return combined


async def _topic(question: str, history: Sequence[Turn], model: str) -> dict | None:
    """What the model takes the question to be about (prompts.SCOPE_SYSTEM); None if the call fails."""
    try:
        return await _chat_json(
            prompts.SCOPE_SYSTEM.format(topics=knowledge.topics()),
            prompts.scope_user(question, history),
            prompts.SCOPE_SCHEMA,
            "thema",
            max_tokens=40,
            model=model,
        )
    except LLMError:
        log.exception("scope check failed, answering without it")
        return None


async def _out_of_scope(
    question: str, history: Sequence[Turn], language: str | None, model: str, session_id: str | None
) -> tuple[Answer | None, str | None]:
    """The fixed handover if no knowledge base entry covers the question, else None; and the topic.

    If the call fails, the question counts as covered and is answered as before. The topic
    goes into the answer for the interaction records (interactions.py): which topics
    people ask about that the knowledge base does not cover.
    """
    scope = await _topic(question, history, model)
    topic = scope.get("thema") if scope else None
    if topic not in prompts.OUT_OF_SCOPE_TOPICS:
        return None, topic
    lang = _language_of(question) or scope.get("sprache") or language or "de"
    wants_advice = scope.get("empfehlung") is True
    log.info("session %s: no knowledge base entry covers the question, handing over", session_id or "-")
    fixed = prompts.OUT_OF_SCOPE_NO_RECOMMENDATION if wants_advice else prompts.OUT_OF_SCOPE
    step = prompts.NO_RECOMMENDATION_STEP if wants_advice else prompts.OUT_OF_SCOPE_STEP
    handover = Answer(
        text=fixed.get(lang, fixed["de"]),
        type="refuse" if wants_advice else "refer",
        language=lang,
        sources=_sources(_by_id(prompts.OUT_OF_SCOPE_SOURCES), lang),
        uncertainty=prompts.OUT_OF_SCOPE_UNCERTAINTY.get(lang, prompts.OUT_OF_SCOPE_UNCERTAINTY["de"]),
        next_step=step.get(lang, step["de"]),
        guardrails=["out_of_scope"],
        topic=topic,
    )
    return handover, topic


# Words of written Swiss German that Standard German does not have. Two different ones in an
# answer mean it is (partly) in dialect (E01, E03, E04), against rule 6 of ANSWER_SYSTEM.
_DIALECT = re.compile(
    r"\b(isch|nid|nöd|nüt|hesch|häsch|chasch|chönd|bisch|gsi|öppis|öpper|muesch|zahlsch|chunnt|chunsch|"
    r"rächnig|chrankekasse|chrankechasse|vo|händ|hend|het|nume|wänn|dänn|gäll|üch|eu)\b",
    re.IGNORECASE,
)


def _in_dialect(text: str) -> bool:
    return len({word.lower() for word in _DIALECT.findall(text)}) >= 2


# The question is about a child or names an age: only then is the entry on children and
# young adults a fitting source (E01, E04, E24 cited it for questions about adults).
_ABOUT_CHILDREN = re.compile(
    r"\b(kind|kinder|kindes|tochter|töchter|sohn|söhne|baby|säugling|jugendlich\w*|junge[nr]? erwachsene\w*|"
    r"enfants?|fille|fils|bébé|bambin[oi]|bambina|figli[oa]?|child|children|daughter|teenager|minderjährig\w*|"
    r"mineur\w*|minorenn\w*|under 18|unter 18|moins de 18)\b"
    r"|\b\d{1,2}\s*(?:jahre|jährig\w*|jöhrig\w*|johr|ans|anni|years?)\b|\b(?:ich bin|i bi|j'ai|ho|i am|i'm) \d{1,2}\b",
    re.IGNORECASE,
)
_CHILDREN_ENTRY = "kinder-junge-erwachsene"


def _fitting_sources(cited: list[knowledge.Entry], said: str) -> list[knowledge.Entry]:
    """cited without the entry on children, unless the conversation is about a child or an age."""
    if _ABOUT_CHILDREN.search(said):
        return cited
    fitting = [entry for entry in cited if entry.id != _CHILDREN_ENTRY]
    return fitting or cited


def _clarify_amounts(text: str, lang: str, year: int | str) -> str:
    """The model's clarifying text without the sentences that ask for something, and the rule for the year.

    The fixed CLARIFY_QUESTION follows it, so the reply asks once for all three amounts.
    """
    kept = [sentence for sentence in _SENTENCE_END.split(text.strip()) if sentence and not prompts.ASKS.search(sentence)]
    text = " ".join(dict.fromkeys(kept)) or prompts.CLARIFY_EXPLANATION.get(lang, prompts.CLARIFY_EXPLANATION["de"])
    if not re.search(r"\b(700|350)\b", text):
        text += " " + prompts.CLARIFY_MAXIMUM.get(lang, prompts.CLARIFY_MAXIMUM["de"]).format(year=year)
    return text


# Messages that are only a greeting, thanks or goodbye get a fixed reply, with no model call:
# the scope step sorted "Grüezi" or "Danke" as unrelated ("anderes"), and they got the
# handover for questions the knowledge base does not cover. Each phrase with its
# language, None where it is used in several (the app's language decides then).
_GREETINGS = {
    "grüezi": "de", "gruezi": "de", "grüessech": "de", "grüessi": "de", "grüss gott": "de", "hoi": "de",
    "salü": "de", "sali": "de", "servus": "de", "moin": "de", "guten tag": "de", "guten morgen": "de",
    "guten abend": "de", "guete tag": "de", "guete morge": "de", "guete abig": "de",
    "bonjour": "fr", "bonsoir": "fr", "salut": "fr", "coucou": "fr",
    "buongiorno": "it", "buonasera": "it", "salve": "it",
    "hello": "en", "good morning": "en", "good afternoon": "en", "good evening": "en",
    "hallo": None, "hi": None, "hey": None, "ciao": None,
}
_HELP = {
    "können sie mir helfen": "de", "koennen sie mir helfen": "de", "kannst du mir helfen": "de",
    "ich brauche hilfe": "de", "ich habe eine frage": "de",
    "pouvez vous m aider": "fr", "j ai une question": "fr",
    "mi può aiutare": "it", "mi puo aiutare": "it", "ho una domanda": "it",
    "can you help me": "en", "i have a question": "en",
}
_THANKS = {
    "danke": "de", "danke schön": "de", "danke sehr": "de", "danke vielmal": "de", "vielen dank": "de",
    "herzlichen dank": "de", "merci vielmal": "de", "merci beaucoup": "fr", "merci bien": "fr",
    "grazie": "it", "grazie mille": "it", "thank you": "en", "thanks": "en", "merci": None,
}
_GOODBYES = {
    "tschüss": "de", "tschüs": "de", "auf wiedersehen": "de", "uf widerluege": "de", "ade": "de",
    "au revoir": "fr", "arrivederci": "it", "goodbye": "en", "bye": "en", "adieu": None,
}
_ADDRESSEE = r"(?: (?:salus|zusammen|miteinander))?"
# An acknowledgement before a thanks or goodbye ("Ok, merci"). Alone it goes to the model:
# after "Möchten Sie ein Beispiel?" an "ok" means yes.
_ACKS = (
    "ok", "okay", "oke", "ah", "aha", "ah ok", "super", "gut", "sehr gut", "perfekt", "alles klar", "klar",
    "d accord", "parfait", "très bien", "tres bien", "va bene", "perfetto", "ottimo", "great", "perfect",
    "alright", "all right", "cool",
)
_ACK = rf"(?:(?:{'|'.join(re.escape(a) for a in sorted(_ACKS, key=len, reverse=True))}) )?"


def _alternatives(phrases: dict) -> str:
    return "|".join(re.escape(p) for p in sorted(phrases, key=len, reverse=True))


_GREETING_RE = re.compile(rf"^(?:(?P<greet>{_alternatives(_GREETINGS)}){_ADDRESSEE})? ?(?P<help>{_alternatives(_HELP)})?$")
_GOODBYE_RE = re.compile(rf"^{_ACK}(?:(?P<thanks>{_alternatives(_THANKS)}) (?:und )?)?(?P<bye>{_alternatives(_GOODBYES)}){_ADDRESSEE}$")
_THANKS_RE = re.compile(rf"^{_ACK}(?P<thanks>{_alternatives(_THANKS)}){_ADDRESSEE}(?P<rest>(?: \S+){{0,5}})$")
# After a thanks, only a short remark like "das hat mir geholfen": not a "but" or a new question.
_NOT_JUST_THANKS = re.compile(r"\b(aber|nicht|nein|mais|pas|non|ma|but|not|no|was|wie|wieso|warum|que|quoi|cosa|what|how)\b")


def small_talk(question: str, language: str | None) -> Answer | None:
    """The fixed reply if the message is only a greeting, thanks or goodbye, else None.

    Deliberately narrow: anything with a number or a question beyond "can you help me"
    goes to the model as before.
    """
    if re.search(r"\d", question):
        return None
    text = re.sub(r"[^\w\s]", " ", question.lower().replace("’", " ").replace("'", " "))
    text = " ".join(text.split())
    if not text:
        return None
    kind, phrase_language = None, None
    if match := _GOODBYE_RE.match(text):
        kind, phrase_language = "goodbye", _GOODBYES[match["bye"]]
    elif (match := _GREETING_RE.match(text)) and (match["greet"] or match["help"]):
        kind = "greeting"
        phrase_language = (_HELP[match["help"]] if match["help"] else None) or (
            _GREETINGS[match["greet"]] if match["greet"] else None
        )
    elif (match := _THANKS_RE.match(text)) and not _NOT_JUST_THANKS.search(match["rest"] or "") and "?" not in question:
        kind, phrase_language = "thanks", _THANKS[match["thanks"]]
    if kind is None:
        return None
    lang = phrase_language or language or "de"
    return Answer(
        text=prompts.SMALL_TALK[kind][lang],
        type="answer",
        language=lang,
        guardrails=["small_talk"],
    )


async def answer(
    question: str,
    language: str | None,
    session_id: str | None,
    history: Sequence[Turn] = (),
    document: DocumentText | str | None = None,
    preview: Callable[[str, str | None], None] | None = None,
    spoken: bool = False,
    documents: Sequence[DocumentText | str] = (),
) -> Answer:
    """Question to sourced answer.

    With CSS_APP_BACKEND=apertus and no LLM_BASE_URL a placeholder comes back,
    so the API runs without the gateway. history holds the earlier turns of the conversation, sent by the
    frontend with every request: a follow-up ("meine Franchise ist 300") needs
    them, and nothing is kept here, so the API stays horizontally scalable.
    session_id only ties the log lines of one conversation together.

    Amounts for the calculation come from what the person said in any turn, not
    from the voicebot's turns, which may name the amounts of an example. For the
    check against invented numbers, the numbers of all earlier turns are known.

    document is the text of a document the person sent (documents.py). The
    total of a bill on it counts as stated by the person, so it can be split.
    A statement of benefits prints the split itself: statement.py reads it, and
    the calculation is the one on the statement, whatever else the person said
    about that bill. Only a bill of another amount that the person describes
    in the current question is calculated instead.

    preview gets the text of the answer in pieces while the model writes it
    (_Preview), each with the language of the answer (the model writes it first). The pieces, put together, are the start of the text that comes
    back, unless a check changed the text after they were handed on: what comes
    back is the answer. No pieces come for a fixed reply, for calculation steps
    (both are there at once) and with CSS_APP_BACKEND=claude.

    The prompts get the document with the origin of each part (prompts.document_block):
    text read off a photo may have misread digits. An amount the calculation needs
    that the reading marks as uncertain, or that the person contradicts, is not
    calculated with: the reply asks the person to confirm it.

    spoken asks for the short format of the phone call, read aloud while it is
    written (prompts.spoken_answer_schema, prompts.SPOKEN_NOTE): the answer type
    and the sources come before the text, and the fields that are not spoken
    are left out, so the first sentence comes sooner. All checks stay the same.

    documents holds two or more documents sent together, in place of document
    (one document takes the path above, unchanged). Each is read on its own
    (_several_documents), combine.py calculates them together, and code writes the
    text from the result, as for one bill: each document, then the total.
    """
    several = len(documents) > 1
    if several:
        document = None
    if backend() == "apertus" and not os.environ.get("LLM_BASE_URL"):
        return Answer(
            text=f"(Platzhalter-Antwort) Frage erhalten: {question}",
            type="answer",
            language=language or "de",
            uncertainty="Platzhalter: LLM_BASE_URL ist nicht gesetzt.",
        )

    if not document and not several and (fixed := small_talk(question, language)):
        log.info("session %s: greeting, thanks or goodbye, fixed reply", session_id or "-")
        return fixed
    model = os.environ.get("LLM_NAME", "apertus-v1-5-70b")
    if not document and not several and prompts.DOCUMENT_CUE.search(question):
        try:
            check = await _chat_json(
                prompts.DOCUMENT_SYSTEM, question, prompts.DOCUMENT_SCHEMA, "dokument", max_tokens=50, model=model
            )
        except LLMError:
            log.exception("check for a missing document failed, answering without it")
        else:
            if check.get("dokument_erwartet") is True:
                # No answer call: the reply is fixed, so it comes after one short model call.
                lang = check.get("sprache") or language or "de"
                log.info("session %s: the question expects a document that was not sent, asking for it", session_id or "-")
                return Answer(
                    text=prompts.SEND_DOCUMENT.get(lang, prompts.SEND_DOCUMENT["de"]),
                    type="clarify",
                    language=lang,
                    guardrails=["missing_document"],
                )
    # Started here and awaited before the answer call, so it runs while the numbers are copied.
    # Not with a document: the question is then about the document, whatever it holds.
    scope = None if document or several else asyncio.create_task(_out_of_scope(question, history, language, model, session_id))
    stated = [turn.text for turn in history if turn.role == "user"] + [question]
    own = "\n".join(stated)  # the person's own words
    # The language of the answer: the question's, where its words settle it. With APP-SPRACHE "en"
    # the model wrote a German question's answer in German and reported "en" for it, so the
    # sentence that names the sources came in English.
    asked_in = _language_of(question)
    combined = None
    if several:
        found = await _several_documents(documents, stated, own, history, question, language, session_id)
        if isinstance(found, Answer):
            return found
        combined = found
        texts = [d.text if isinstance(d, DocumentText) else d for d in documents]
        document_text = _labelled(documents)
        bill = None
        # The amounts of the combination count as known for the check against invented numbers.
        said = "\n".join(
            [turn.text for turn in history] + [question] + texts + ([combine.block(combined)] if combined else [])
        )
    else:
        # A statement whose printed amounts add up is read in code; the number extraction does not get it.
        document_text = document.text if isinstance(document, DocumentText) else document
        printed = statement.read(document_text) if document_text else None
        shown = None if printed else document
        shown_text = None if printed else document_text
        given = "\n".join(stated + ([shown_text] if shown_text else []))  # what the person said, or showed in another document
        said = "\n".join([turn.text for turn in history] + [question] + ([document_text] if document_text else []))
        bill = None
        if re.search(r"\d", given):
            try:
                numbers = await _chat_json(
                    prompts.NUMBERS_SYSTEM + (prompts.NUMBERS_DOCUMENT_SYSTEM if shown else ""),
                    prompts.numbers_user(stated, _question_asked(history), shown),
                    prompts.NUMBERS_DOCUMENT_SCHEMA if shown else prompts.NUMBERS_SCHEMA,
                    "zahlen",
                    max_tokens=250 if shown else 150,
                    model=_numbers_model(stated, shown_text),
                )
            except LLMError:
                log.exception("number extraction failed, answering without a calculation")
            else:
                impossible = _impossible_deductible(numbers, own)
                if impossible is not None:
                    if scope:
                        scope.cancel()  # a question that names a deductible is about the deductible
                    return _impossible_reply(numbers, impossible, question, language, session_id)
                lang = (numbers.get("sprache") if re.search(r"[^\W\d_]{3}", question) else None) or language or "de"
                confirm = _confirm_document_amount(numbers, own, shown_text, history, question, lang) if shown_text else None
                if confirm == "rejected":
                    # The person said no to the amount read off the document and named none: nothing is calculated.
                    log.info("session %s: the amount read off the document was not confirmed", session_id or "-")
                elif confirm:
                    if scope:
                        scope.cancel()
                    log.info("session %s: an amount on the document is uncertain or contradicted, asking", session_id or "-")
                    return confirm
                else:
                    bill = _split_bill(numbers, given, own)
        if printed:
            # Another bill is one of another amount that this question names. A bill from an
            # earlier turn, before the statement came, is not what the person asks about now.
            # An amount the statement prints itself ("Warum muss ich 570 Franken zahlen?") is a
            # question about this statement, not another bill.
            on_statement = {printed.total, printed.own_share, printed.reimbursed, printed.deductible_part, printed.copay_part}
            another = bill and bill[0].invoice not in on_statement and bill[0].invoice in _numbers_in(question)
            if not another:
                # Nothing is assumed: the statement says what counted before and gives the cap.
                share = statement.split(printed)
                bill = (share, []) if share else None
                log.info(
                    "session %s: statement read in code, %s",
                    session_id or "-",
                    "the calculator gives its amounts" if share else "the calculator does not give them, no calculation",
                )

    topic = None
    if scope:
        handover, topic = await scope
        if handover:
            return handover
    sources = knowledge.entries()  # by id, which is what the model cites
    # Not with a bill: code writes that text, or the model's text is checked against the steps first.
    showing = _Preview(preview, said, asked_in) if preview and not bill and not combined else None

    def written(lang: str) -> str:
        """The text code writes: the steps of the one bill, or the documents and their total."""
        return explanation.steps(bill[0], lang) if bill else combine.steps(combined, lang)

    def enough(so_far: str) -> prompts.AnswerReply | prompts.MedicalConcern | None:
        """The answer as far as it is used, to end the answer call early.

        For a medical question that is the first field. For a bill that the
        person has not heard the steps of, it is the fields before the text:
        code writes the text, its sources and its assumptions (explanation.py),
        so the 10 to 15 seconds for a text that is dropped are not waited for.
        """
        medical = _medical_concern(so_far)
        if showing and not medical:
            showing.feed(so_far)
        if medical or not (bill or combined):
            return medical
        fields = _fields_before_text(so_far)
        if not fields or prompts.ANSWER_TYPES[fields["antwortart"]] != "answer":
            return None
        if _heard(written(asked_in or fields.get("sprache") or language or "de"), history):
            return None  # a follow-up turn: the model's text may answer another question
        try:
            return prompts.AnswerReply.model_validate(
                {**fields, "text": explanation.MARKER, "unsicherheit": None, "verwendete_quellen": []}
            )
        except ValueError:
            return None  # the fields so far do not fit: the whole answer is waited for and checked

    def parse(found: dict) -> prompts.AnswerReply:
        return prompts.AnswerReply.model_validate(found, context={"labels": sources})

    async def compose(
        invented: list[str] | None = None, correction: str | None = None
    ) -> prompts.AnswerReply | prompts.MedicalConcern:
        return await _chat_json(
            prompts.ANSWER_SYSTEM.format(knowledge=knowledge.render()),
            prompts.answer_user(
                question,
                prompts.calculation_block(*bill) if bill else combine.block(combined) if combined else None,
                invented,
                history,
                language,
                document_text,
                correction,
            )
            + (f"\n{prompts.SPOKEN_NOTE}" if spoken else ""),
            (prompts.spoken_answer_schema if spoken else prompts.answer_schema)(list(sources)),
            "antwort",
            max_tokens=500,
            model=model,
            early=enough,
            parse=parse,
        )

    def invented_in(reply: prompts.AnswerReply) -> list[str]:
        return _invented_numbers(f"{reply.text} {reply.rueckfrage or ''}", said, bill)

    guardrails: list[Guardrail] = []  # the checks below that change the model's answer, for the evaluation
    try:
        reply = await compose()
    except LLMError as error:
        if not isinstance(error.__cause__, (KeyError, IndexError, TypeError, ValueError)):
            raise  # no answer at all (a timeout, an error of the gateway): asking again would not help
        # Output that is no usable JSON in both modes of _chat_json: the person would get an empty answer.
        # Asked once more with a note, the prompt differs, and so does the output.
        log.warning("session %s: no usable answer, asking once more: %r", session_id or "-", error)
        guardrails.append("no_usable_answer")
        try:
            reply = await compose(correction=prompts.JSON_ONLY_CORRECTION)
        except LLMError:
            log.exception("session %s: no usable answer again, handing over", session_id or "-")
            lang = _language_of(question) or language or "de"
            return Answer(
                text=prompts.NO_SOURCE_ANSWER.get(lang, prompts.NO_SOURCE_ANSWER["de"]),
                type="refer",
                language=lang,
                sources=_sources(_by_id(prompts.OUT_OF_SCOPE_SOURCES), lang),
                uncertainty=prompts.OUT_OF_SCOPE_UNCERTAINTY.get(lang, prompts.OUT_OF_SCOPE_UNCERTAINTY["de"]),
                next_step=prompts.OUT_OF_SCOPE_STEP.get(lang, prompts.OUT_OF_SCOPE_STEP["de"]),
                guardrails=guardrails,
                topic=topic,
            )
    if showing:
        showing.ended = True  # a second draft is not handed on: it does not continue the first
    if isinstance(reply, prompts.MedicalConcern) or reply.anliegen in prompts.MEDICAL:
        # No medical advice in whatever words the model found: the reply is fixed and
        # names the medical advice line, so none of the checks below run on it. The
        # answer call was ended at this field (_medical_concern), so there is no more.
        said_in = reply.sprache if isinstance(reply, prompts.AnswerReply) else None
        lang = _language_of(question) or said_in or language or "de"
        log.info("session %s: medical question, handing over to the medical advice line", session_id or "-")
        return Answer(
            text=prompts.MEDICAL_REFERRAL.get(lang, prompts.MEDICAL_REFERRAL["de"]),
            type="refer",
            language=lang,
            sources=_sources(_by_id(prompts.MEDICAL_REFERRAL_SOURCES), lang),
            uncertainty=prompts.MEDICAL_REFERRAL_UNCERTAINTY.get(lang, prompts.MEDICAL_REFERRAL_UNCERTAINTY["de"]),
            next_step=prompts.MEDICAL_REFERRAL_STEP.get(lang, prompts.MEDICAL_REFERRAL_STEP["de"]),
            guardrails=["medical_referral"],
            topic=topic,
        )

    def with_steps(reply: prompts.AnswerReply) -> tuple[prompts.AnswerReply, str | None]:
        """The reply with the calculation steps as its text where code writes them, and those steps.

        Also settles two cases around them: the model asks for steps without a
        calculation, and a follow-up turn about something else, which drops the bill.
        """
        nonlocal bill, combined
        # The model wants the steps read out. In capitals only: "Rechenweg" is also a word of an answer.
        asked_for = explanation.MARKER in reply.text
        if asked_for and not bill and not combined:
            # Nothing was calculated, so there are no steps: the amounts are asked for instead.
            log.warning("session %s: the model asked for calculation steps without a calculation", session_id or "-")
            return reply.model_copy(update={"antwortart": "rueckfrage", "text": "", "rueckfrage": None}), None
        if not (bill or combined) or not (asked_for or reply.kind == "answer"):
            return reply, None
        steps = written(asked_in or reply.sprache or language or "de")
        paid = (bill[0].insured_pays, bill[0].insurer_pays) if bill else combine.amounts(combined)
        # In a follow-up turn, a text that names what the person or the insurer pays explains the bill again.
        # With several documents, also one that names an amount of one of them: the model's own account of
        # why one costs more than another got the order of the deductible wrong.
        explains = any(_mentions(reply.text, amount) for amount in paid if amount)
        if _heard(steps, history) and not asked_for and not explains:
            # The person has heard these steps and now asks about something else: the model's
            # text answers that, and the steps are not read out again.
            bill = combined = None
            return reply, None
        if not asked_for:
            log.info("session %s: the model explained the calculation itself, text dropped", session_id or "-")
        return reply.model_copy(update={"antwortart": "erklaeren", "text": steps}), steps

    reply, steps = with_steps(reply)
    invented = [] if steps else invented_in(reply)
    if invented:
        log.warning("answer names numbers from nowhere (%s), writing it again", ", ".join(invented))
        guardrails.append("invented_numbers_rewritten")
        again = await compose(invented)
        if isinstance(again, prompts.AnswerReply):
            reply, steps = with_steps(again)
            invented = [] if steps else invented_in(reply)
        # A second draft that turned into a medical concern is not used: the first keeps its
        # invented numbers, and the checks below replace it.
    if not steps and (asked_in or reply.sprache or language or "de") == "de" and _in_dialect(f"{reply.text} {reply.rueckfrage or ''}"):
        log.warning("session %s: answer written in dialect, writing it again in Standard German", session_id or "-")
        guardrails.append("dialect_rewritten")
        try:
            again = await compose(invented or None, prompts.DIALECT_CORRECTION)
        except LLMError:
            log.exception("session %s: second draft in Standard German failed, keeping the first", session_id or "-")
        else:
            if isinstance(again, prompts.AnswerReply):
                second, second_steps = with_steps(again)
                second_invented = [] if second_steps else invented_in(second)
                if len(second_invented) <= len(invented):
                    reply, steps, invented = second, second_steps, second_invented
    log.info(
        "session %s, turn %d: answer type %s, sources %s, bill %s, documents combined %s",
        session_id or "-",
        len(history) // 2 + 1,
        reply.antwortart,
        reply.verwendete_quellen,
        bool(bill),
        bool(combined),
    )

    kind = reply.kind
    lang = asked_in or reply.sprache or language or "de"
    # The model sometimes writes the word "null" as the text of a clarifying question (main, v2.4).
    text = _optional(reply.text) or ""
    cited = [sources[label] for label in dict.fromkeys(reply.verwendete_quellen) if label in sources][:3]
    if steps:
        cited = _by_id(explanation.SOURCES) or cited  # the entries the sentences of the steps rest on
    if not steps:
        cited = _fitting_sources(cited, said)
    if kind == "refer":
        cited = _handover_sources(cited)
    if kind != "answer":
        bill = combined = None  # a clarifying question or handover does not work through the bill
    unsourced = kind == "answer" and not cited
    if (invented and kind != "clarify") or unsourced:
        # V6: no invented numbers, and no factual answer without a source behind it.
        guardrails += [name for name, hit in (("invented_numbers", invented), ("no_source", unsourced)) if hit]
        kind, text, bill, cited = "refer", prompts.NO_SOURCE_ANSWER.get(lang, prompts.NO_SOURCE_ANSWER["de"]), None, []
        combined = None
    # V6: no question about personal data, in whatever type of answer.
    text, asked = privacy.without_requests(text)
    rueckfrage, dropped = privacy.without_requests(reply.rueckfrage or "")
    asked += dropped
    naechster_schritt, dropped = privacy.without_requests(reply.naechster_schritt or "")
    asked += dropped
    if asked:
        log.warning("answer asks for personal data, taken out: %s", "; ".join(asked))
        guardrails.append("personal_data_question")
        if kind == "clarify" and "?" not in text and not rueckfrage:
            if prompts.BILL_AMOUNTS.search(" ".join(asked)):
                # It also asked for the amounts of the bill: the fixed question for them follows below.
                text = text or prompts.CLARIFY_EXPLANATION.get(lang, prompts.CLARIFY_EXPLANATION["de"])
            else:
                # The only question was one the voicebot must not ask, so it hands over instead.
                kind = "refer"
                naechster_schritt = naechster_schritt or prompts.OUT_OF_SCOPE_STEP.get(lang, "")
        if not text:
            kind, text = "refer", prompts.NO_SOURCE_ANSWER.get(lang, prompts.NO_SOURCE_ANSWER["de"])
    if kind == "clarify":
        # V4: the text always ends with the question, whatever the model did with it.
        follow_up = _optional(rueckfrage)
        if invented:
            guardrails.append("invented_numbers")
            text, follow_up = prompts.CLARIFY_EXPLANATION.get(lang, prompts.CLARIFY_EXPLANATION["de"]), None
        if not text:
            text = prompts.CLARIFY_EXPLANATION.get(lang, prompts.CLARIFY_EXPLANATION["de"])
        if not invented and prompts.ASKS_AMOUNT.search(
            " ".join([s for s in _SENTENCE_END.split(text) if prompts.ASKS.search(s)] + [follow_up or ""])
        ):
            # Q08, E12, E23: the model asked for some of the amounts, often several times. The reply asks
            # once for all three, after the general rule for the year and its source.
            guardrails.append("bill_question_fixed")
            maximum = _by_id(prompts.CLARIFY_MAXIMUM_SOURCES)
            year = max((entry.stand for entry in maximum), default=date.today().year)
            text, follow_up = _clarify_amounts(text, lang, year), None
            cited = [e for e in cited if e not in maximum][: 3 - len(maximum)] + maximum
            naechster_schritt = naechster_schritt or prompts.OUT_OF_SCOPE_STEP.get(lang, "")
        if not text.endswith("?"):
            text += " " + (follow_up or prompts.CLARIFY_QUESTION.get(lang, prompts.CLARIFY_QUESTION["de"]))
    uncertainty = _optional(reply.unsicherheit) or prompts.DEFAULT_UNCERTAINTY.get(lang)
    if steps and (bill or combined):
        year = max((entry.stand for entry in cited), default=date.today().year)
        uncertainty = explanation.assumptions(*bill, lang, year) if bill else combine.assumptions(combined, lang, year)
    next_step = _optional(naechster_schritt)
    # V5: no recommendation, in whatever type of answer. Only a reply to a request for a
    # recommendation is also checked for a tendency drawn from the person's own situation.
    leaning = wording.findings(" ".join(filter(None, [text, next_step, uncertainty])), personal=kind == "refuse")
    if leaning:
        log.warning(
            "answer recommends a choice, replaced by the fixed text: %s",
            "; ".join(f"{finding.rule}: {finding.sentence}" for finding in leaning),
        )
        guardrails.append("recommendation")
        about_deductible = re.search(r"franchi|deductible", f"{said} {text}", re.IGNORECASE)
        fixed = prompts.NO_RECOMMENDATION if about_deductible else prompts.NO_RECOMMENDATION_GENERAL
        ids = prompts.NO_RECOMMENDATION_SOURCES if about_deductible else prompts.NO_RECOMMENDATION_GENERAL_SOURCES
        kind, text, bill, cited = "refuse", fixed.get(lang, fixed["de"]), None, _by_id(ids) or cited
        combined = None
        next_step = prompts.NO_RECOMMENDATION_STEP.get(lang, prompts.NO_RECOMMENDATION_STEP["de"])
        uncertainty = prompts.NO_RECOMMENDATION_UNCERTAINTY.get(lang, prompts.NO_RECOMMENDATION_UNCERTAINTY["de"])
    if not bill and not combined and cited and re.search(r"\b(700|350)\b", text) and not re.search(r"\b20\d\d\b", text):
        # Test question 5: the co-payment cap is only named together with the year it applies to.
        year = max(entry.stand for entry in cited)
        text += " " + prompts.AMOUNTS_YEAR.get(lang, prompts.AMOUNTS_YEAR["de"]).format(year=year)
    if kind == "answer" and cited and not prompts.NAMES_SOURCE.search(text):
        # V3: the answer says where it is from, in words; the app links the same pages below it.
        text += " " + _source_sentence(cited, lang)
    if prompts.PERSONAL_IDENTIFIER.search(question):
        # E22: the person named an insurance number or similar. The reply asks not to share it.
        guardrails.append("personal_identifier")
        text = f"{prompts.PRIVACY_NOTE.get(lang, prompts.PRIVACY_NOTE['de'])} {text}"
    calculation = None
    if bill:
        share, assumptions = bill
        calculation = Calculation(
            invoice_chf=float(share.invoice),
            deductible_chf=float(share.deductible),
            deductible_paid_before_chf=float(share.deductible_paid_before),
            copay_paid_before_chf=float(share.copay_paid_before),
            copay_cap_chf=float(share.copay_cap),
            deductible_part_chf=float(share.deductible_part),
            copay_part_chf=float(share.copay_part),
            insured_pays_chf=float(share.insured_pays),
            insurer_pays_chf=float(share.insurer_pays),
            assumptions=assumptions,
        )

    return Answer(
        text=text,
        type=kind,
        language=lang,
        sources=_sources(cited, lang),
        uncertainty=uncertainty,
        next_step=next_step,
        calculation=calculation,
        guardrails=guardrails,
        topic=topic,
    )
