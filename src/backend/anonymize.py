"""Anonymization: remove everything that identifies a person BEFORE a text is stored.

Every text of a person that the API keeps goes through anonymize() first, and
only its output may be written to a file, a database, a log or an analytics
tool. Today that is the comment of a rating and the question and the answer a
person shared with it (interactions.py, level 3 in README.md); any other text
kept later has to take the same way.
The raw text stays in memory and is dropped after the answer.

    "Ich bin Anna Müller, AHV 756.1234.5678.97, wohne in Sion"
 -> "Ich bin [PERSON], AHV [AHV_NUMBER], wohne in [CITY]"

HOW

Two detectors run on the same original text and the UNION of what they find is
replaced. For storage a missed name is a data leak, while an extra [CITY] costs
almost nothing, so precision is traded for recall.

  1. Rules, always:
     - Swiss formats the model doesn't reliably know: AHV number, CH IBAN,
       Swiss phone numbers, e-mail addresses.
     - Words that announce what follows: a name after "ich heisse", "je
       m'appelle", "Frau", "Dr." ...; a number after "Policennummer", "numéro
       d'assurée", "policy number" ...; a place after "wohne in", "j'habite
       à" ...; the name of a hospital after "Spital", "hôpital de" ...
     - Any run of six or more digits (insurance, policy and claim numbers,
       dates of birth; also an amount of that length), as the formats of the
       CSS numbers are not known here.
  2. Fastino GLiNER2-PII (fastino/gliner2-privacy-filter-PII-multi, 307M,
     Apache-2.0), with PII_MODEL set: trained on DE/FR/IT/EN/ES/PT/NL with 42
     PII types. It runs in the API process (CUDA, Apple Silicon or CPU), so
     nothing leaves the machine; it is downloaded from Hugging Face on first
     use and needs the anonymize extra: uv sync --extra anonymize.

The rules and thresholds were chosen on tests/anonymize_cases.json: made-up
rating comments in German, Swiss German, French, Italian and English, each with
what must go and what must stay. README.md has the results.

Failure is closed: when the model cannot be loaded or fails on a text,
anonymize() returns None and the text is not kept. A missing library is found
at startup instead (load()).

LIMITS (read before calling the output "anonymous")

* This is pseudonymisation. "My knee surgery in March at the Sion hospital"
  has no name in it but can still point to one person. Shorter retention, or
  no storage, for messages with concrete health details needs a classifier of
  them, which is not built.
* Romansh and Swiss-German written dialect are not covered by the training data.
* The model over-predicts person names, so name labels need more confidence
  (LABEL_THRESHOLDS), and the names of insurers and CSS products are never
  replaced (KEEP).
"""

from __future__ import annotations

import logging
import os
import re
import threading
from functools import cache

log = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# Labels: what counts as "identifying"
# --------------------------------------------------------------------------
# Every GLiNER2-PII label that can identify a person, directly (name, AHV) or in
# combination with other details (city + date of birth). All of them are replaced.
PII_LABELS = [
    # who the person is
    "person", "full_name", "first_name", "middle_name", "last_name", "date_of_birth",
    # how to reach them / where they live
    "email", "phone_number", "address", "street_address", "city",
    "state_or_region", "postal_code", "country",
    # official numbers (AHV/AVS, passport, driving licence, tax)
    "government_id", "national_id_number", "passport_number",
    "drivers_license_number", "license_number", "tax_id", "tax_number",
    # money: accounts and cards
    "bank_account", "account_number", "routing_number", "iban",
    "payment_card", "card_number",
    # online identity and CSS customer / policy / claim numbers
    "username", "ip_address", "account_id", "sensitive_account_id",
    # dates tied to a person, e.g. "operated on 12 March"
    "sensitive_date",
]  # fmt: skip

# These don't identify anyone, but are never stored in plain text either (people do
# read out card codes or passwords). Set to [] to keep them.
SECRET_LABELS = ["password", "secret", "api_key", "access_token", "recovery_code", "card_cvv", "card_expiry"]

# Deliberately NOT replaced: document_date, expiration_date, transaction_date.
# "My invoice from October" is useful for analytics and identifies no one.

LABELS = PII_LABELS + SECRET_LABELS

# --------------------------------------------------------------------------
# Thresholds: low = replace more
# --------------------------------------------------------------------------
DEFAULT_THRESHOLD = 0.35
# Name labels and "country" are over-predicted (e.g. "Swica", "Schweiz"),
# so they need more confidence before they are replaced.
NAME_THRESHOLD = 0.5
LABEL_THRESHOLDS = {
    label: NAME_THRESHOLD for label in ("person", "full_name", "first_name", "middle_name", "last_name", "country")
}

# What the model and the cue rules may never replace: insurers, CSS products and terms of
# the insurance that the model took for names, usernames or places. A span that holds more
# than such a term ("AHV 756.1234.5678.97") is still replaced.
KEEP = {
    term.casefold()
    for term in (
        "CSS", "myCSS", "Arcosana", "Intras", "Helsana", "Swica", "Sanitas", "Visana", "Concordia",
        "Groupe Mutuel", "Assura", "KPT", "Atupri", "Sympany", "ÖKK", "EGK", "Agrisano", "Medgate",
        "Spitex", "Suva", "AHV", "AVS", "IV", "AI", "KVG", "LAMal", "VVG", "LCA",
        "Schweiz", "Suisse", "Svizzera", "Switzerland",
    )
}  # fmt: skip

# --------------------------------------------------------------------------
# Rules: Swiss formats and cue words -> deterministic
# --------------------------------------------------------------------------
_NAME = r"[A-ZÀ-ÖØ-Þ][\w'’]*(?:-[\w'’]+)*"  # a capitalised word, also Marie-Claire, Chaux-de-Fonds
_NAMES = rf"{_NAME}(?:\s+(?:(?:von|van|de|di|da|del|du|le|la)\s+)?{_NAME}){{0,2}}"

# In this order: where two rules find the same span, the first one names it. A rule
# with a group named "x" replaces only that group, so the cue word stays readable.
REGEX_RULES = [
    # AHV/AVS number: 756.1234.5678.97 (also spoken/transcribed with spaces)
    ("AHV_NUMBER", re.compile(r"\b756[.\s]?\d{4}[.\s]?\d{4}[.\s]?\d{2}\b")),
    # Swiss IBAN: CH93 0076 2011 6238 5295 7
    ("IBAN", re.compile(r"\bCH\d{2}(?:\s?[0-9A-Z]{4}){4}\s?[0-9A-Z]\b", re.I)),
    # Swiss phone numbers: +41 79 123 45 67 / 079 123 45 67
    ("PHONE_NUMBER", re.compile(r"(?:\+41|0041|\b0)\s?\d{2}\s?\d{3}\s?\d{2}\s?\d{2}\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    # A number after a word for one: "Policennummer ist 12345", "numéro d'assurée: 4711".
    (
        "ID_NUMBER",
        re.compile(
            r"(?i:\b(?:(?:versicherten|kunden|policen|vertrags|schaden|referenz|fall|mitglied)[\s-]*(?:nummer|nr\.?)"
            r"|num[ée]ro(?:\s+(?:d['’]\s*assur[ée]e?|de\s+(?:police|client|contrat|sinistre)))?"
            r"|numero(?:\s+(?:di\s+)?(?:polizza|cliente|assicurat[oa]|contratto))?|n°|nr\.?|no\."
            r"|(?:policy|customer|member|insurance|claim)\s+(?:number|no\.?)))"
            r"(?:\s+(?:ist|lautet|est|è|is))?\s*[:#]?\s*(?P<x>\d[\d.\s/-]{2,}\d)"
        ),
    ),
    # A name after "ich heisse", "Frau", "Dr." ...: "Frau Keller", "je m'appelle Jean Dupont".
    (
        "PERSON",
        re.compile(
            r"(?i:\b(?:ich\s+heisse|ich\s+heiße|i\s+heisse|mein\s+name\s+ist|je\s+m['’]\s*appelle|mon\s+nom\s+est"
            r"|ici|mi\s+chiamo|il\s+mio\s+nome\s+è|my\s+name\s+is"
            r"|frau|herr|herrn|madame|mme|monsieur|mademoiselle|signora|signor|signorina|sig\.ra|sig\."
            r"|mr|mrs|ms|miss|dr|prof)\b\.?)\s+(?:(?i:med|méd)\.?\s+)?(?P<x>" + _NAMES + ")"
        ),
    ),
    # A place after "wohne in", "j'habite à" ...: where the person lives.
    (
        "CITY",
        re.compile(
            r"(?i:\b(?:wohne|wohnen|wohnhaft|lebe|j['’]\s*habite|habite|abito|vivo|i\s+live|living)\s+"
            r"(?:in|z|à|a|au|en|at)\s+)(?:(?i:der|dem)\s+)?(?P<x>" + _NAMES + ")"
        ),
    ),
    # The name of a hospital or clinic: "im Spital Sion", "hôpital de Martigny".
    (
        "PLACE",
        re.compile(
            r"(?i:\b(?:kantons|universitäts|kinder|regional)?(?:spital|klinik|hôpital|clinique|ospedale|clinica|hospital)"
            r"\s+(?:(?:de|du|des|d['’]|di|del|della|von|in)\s*)?)(?P<x>" + _NAMES + ")"
        ),
    ),
]
# The CSS insured-person, policy and claim number formats are not known here. Until they
# are, any run of six or more digits with at most two separators between two digits is
# taken out (100.000.001, 12.03.1985). It runs last, after the model, so a number it
# names keeps its label. Amounts and years of the insurance ("Franchise 2500",
# "1'000 Franken", "2026") stay.
LONG_NUMBER = ("ID_NUMBER", re.compile(r"\+?\d(?:[\s.'’/-]{0,2}\d){5,}"))

# GLiNER2 reads a limited number of words at once; longer texts go in pieces.
_CHUNK_CHARS = 1500

_lock = threading.Lock()  # one prediction at a time: /feedback runs in a thread pool


def model_name() -> str | None:
    """PII_MODEL: the Hugging Face name of the model, or a local folder; None = rules only."""
    return os.environ.get("PII_MODEL", "").strip() or None


@cache
def _model(name: str):
    from gliner2 import GLiNER2  # the anonymize extra

    return GLiNER2.from_pretrained(name)


def load() -> None:
    """Load the model now when PII_MODEL is set, so a wrong setup stops the API at startup."""
    if name := model_name():
        try:
            _model(name)
        except ImportError as error:
            raise RuntimeError("PII_MODEL is set but GLiNER2 is not installed: uv sync --extra anonymize") from error


def _threshold(label: str) -> float:
    return LABEL_THRESHOLDS.get(label, DEFAULT_THRESHOLD)


# --------------------------------------------------------------------------
# Detection
# --------------------------------------------------------------------------
def _chunks(text: str) -> list[tuple[int, str]]:
    """The text in pieces of at most _CHUNK_CHARS, with their offsets.

    A piece ends after a sentence if it can, else at a space, so that no name is cut in two.
    """
    pieces, start = [], 0
    while len(text) - start > _CHUNK_CHARS:
        window = text[start : start + _CHUNK_CHARS]
        breaks = [m.end() for m in re.finditer(r"[.!?]\s+", window)] or [m.end() for m in re.finditer(r"\s+", window)]
        end = start + (breaks[-1] if breaks else _CHUNK_CHARS)
        pieces.append((start, text[start:end]))
        start = end
    if start < len(text):
        pieces.append((start, text[start:]))
    return pieces


def _kept(words: str) -> bool:
    return words.strip(" .,;:!?'\"").casefold() in KEEP


def _rule_spans(rules, text: str) -> list[tuple[int, int, str]]:
    spans = []
    for label, rule in rules:
        for match in rule.finditer(text):
            if "x" in rule.groupindex:  # a cue rule: like the model, it may not take a term in KEEP
                if _kept(match.group("x")):
                    continue
                spans.append((*match.span("x"), label))
            else:
                spans.append((*match.span(), label))
    return spans


def _model_spans(text: str, name: str) -> list[tuple[int, int, str]]:
    """(start, end, LABEL) of what the model finds, without the terms in KEEP."""
    model = _model(name)
    spans: list[tuple[int, int, str]] = []
    with _lock:
        for offset, piece in _chunks(text):
            found = model.extract_entities(
                piece, LABELS, threshold=DEFAULT_THRESHOLD, include_confidence=True, include_spans=True
            )
            for label, items in found.get("entities", found).items():
                for item in items:
                    if item.get("confidence", 1.0) < _threshold(label):
                        continue
                    start, end = offset + item["start"], offset + item["end"]
                    if not _kept(text[start:end]):
                        spans.append((start, end, label.upper()))
    return spans


def find_pii(text: str) -> list[tuple[int, int, str]]:
    """(start, end, LABEL) spans from all detectors, in the order they name a span."""
    spans = _rule_spans(REGEX_RULES, text)
    if name := model_name():
        spans += _model_spans(text, name)
    return spans + _rule_spans([LONG_NUMBER], text)


# --------------------------------------------------------------------------
# Replacement
# --------------------------------------------------------------------------
def _replace(text: str, spans: list[tuple[int, int, str]]) -> tuple[str, dict[str, int]]:
    """The text with every span replaced by [LABEL], and how many of each label.

    Overlapping or touching spans become one, so no part of either stays. Of spans
    that start at the same place, the longest names it ("Anna Müller" is a FULL_NAME,
    not a FIRST_NAME); of equal ones, the first detector.
    """
    merged: list[list] = []
    for start, end, label in sorted(spans, key=lambda span: (span[0], -span[1])):  # stable: detector order
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end, label])
    parts, position, counts = [], 0, {}
    for start, end, label in merged:
        parts += [text[position:start], f"[{label}]"]
        position = end
        counts[label] = counts.get(label, 0) + 1
    return "".join(parts) + text[position:], counts


def anonymize(text: str | None) -> tuple[str | None, dict[str, int]]:
    """The text with every identifying span replaced by [LABEL], and the count per label.

    The text is None if nothing is left or the model failed: then nothing may be kept.
    The counts are safe to store and useful for monitoring (a sudden drop in
    [PERSON] after a model update is a red flag).
    """
    text = text or ""
    if not text.strip():
        return None, {}
    try:
        redacted, counts = _replace(text, find_pii(text))
    except Exception:
        # Not the text itself in the log: it is what must not be kept.
        log.exception("anonymization failed, the text is not kept")
        return None, {}
    return " ".join(redacted.split()) or None, counts


if __name__ == "__main__":
    import sys

    sample = " ".join(sys.argv[1:]) or (
        "Grüezi, ich bin Anna Müller, AHV 756.1234.5678.97. "
        "Meine Nummer ist 079 123 45 67 und ich wohne an der Rue du Rhône 12 in Sion."
    )
    print(anonymize(sample))
