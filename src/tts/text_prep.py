"""Prepares an answer for reading aloud.

The voicebot's answers are written for the screen: phone numbers, amounts,
law references, abbreviations and some Markdown. A TTS model reads those
literally ("zett punkt be punkt") or guesses. This module rewrites them into
words the model says correctly, for de, fr, it and en.

Each rule is a small function; prepare() runs them in a fixed order (phone
numbers before amounts, so the digits of a number are not read as francs).
"""

from __future__ import annotations

import re

LANGUAGES = ("de", "fr", "it", "en")

# --- Markdown and links -------------------------------------------------------

_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_URL = re.compile(r"https?://(?:www\.)?([^/\s)]+)[^\s)]*")
_EMPHASIS = re.compile(r"(\*\*|__|\*|`)(.+?)\1")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
_SENTENCE_END = (".", "!", "?", ":", ";", "…")


def strip_markdown(text: str) -> str:
    """Links keep their text, URLs their domain; list items become sentences."""
    text = _LINK.sub(r"\1", text)
    text = _URL.sub(r"\1", text)
    text = _EMPHASIS.sub(r"\2", text)
    lines = []
    for line in text.splitlines():
        line = _BULLET.sub("", _HEADING.sub("", line)).strip()
        if not line:
            continue
        # Without a full stop the model runs list items into one breathless sentence.
        lines.append(line if line.endswith(_SENTENCE_END) else line + ".")
    return " ".join(lines)


# --- Phone numbers ------------------------------------------------------------

_SPACE = r"[  ]"
# +41 58 277 77 77
_PHONE_INTERNATIONAL = re.compile(rf"\+\d{{2}}(?:{_SPACE}\d{{2,3}}){{3,4}}(?!\d)")
# 058 277 77 77, 0844 277 277
_PHONE_NATIONAL = re.compile(rf"(?<![\d.,'’])0\d{{2,3}}(?:{_SPACE}\d{{2,3}}){{2,3}}(?!\d)")
_PLUS = {"de": "plus", "fr": "plus", "it": "più", "en": "plus"}


def _speak_phone(number: str, language: str) -> str:
    groups = re.split(_SPACE, number)
    spoken = []
    for group in groups:
        prefix = ""
        if group.startswith("+"):
            prefix, group = _PLUS[language] + " ", group[1:]
        # Digit by digit, a comma between the groups: "0 8 4 4, 2 7 7, 2 7 7".
        spoken.append(prefix + " ".join(group))
    return ", ".join(spoken)


def phone_numbers(text: str, language: str) -> str:
    """Phone numbers are read digit by digit, with a pause between the groups."""
    text = _PHONE_INTERNATIONAL.sub(lambda m: _speak_phone(m.group(), language), text)
    return _PHONE_NATIONAL.sub(lambda m: _speak_phone(m.group(), language), text)


# --- 24/7 ---------------------------------------------------------------------

_AROUND_THE_CLOCK = re.compile(r"(?<![\d/])24\s*/\s*7(?![\d/])")
_AROUND_THE_CLOCK_WORDS = {
    "de": "rund um die Uhr",
    "fr": "24 heures sur 24",
    "it": "24 ore su 24",
    "en": "around the clock",
}


def around_the_clock(text: str, language: str) -> str:
    return _AROUND_THE_CLOCK.sub(_AROUND_THE_CLOCK_WORDS[language], text)


# --- Amounts and percentages ---------------------------------------------------

# 1'500 or 1’500 (Swiss thousands separator) -> 1500
_THOUSANDS = re.compile(r"(?<=\d)['’](?=\d{3}(?!\d))")
_AMOUNT = r"(\d+)(?:[.,](\d{2}|–|-{1,2}))?"
_CURRENCY_BEFORE = re.compile(rf"\b(?:CHF|SFr\.|Fr\.)\s?{_AMOUNT}")
_CURRENCY_AFTER = re.compile(rf"(?<![\d.,]){_AMOUNT}\s?(?:CHF|Fr\.|Franken|francs?|franchi|franco)(?![\w])")
_FRANCS = {"de": "Franken", "fr": "francs", "it": "franchi", "en": "Swiss francs"}
_PERCENT = re.compile(r"(\d+(?:[.,]\d+)?)\s?%")
_PERCENT_WORDS = {"de": "Prozent", "fr": "pour cent", "it": "per cento", "en": "percent"}


def _speak_amount(match: re.Match, language: str) -> str:
    francs, cents = match.group(1), match.group(2)
    spoken = f"{francs} {_FRANCS[language]}"
    if cents and cents.isdigit() and cents != "00":
        spoken += f" {int(cents)}"  # "12 Franken 50", as it is said at the counter
    return spoken


def amounts(text: str, language: str) -> str:
    """CHF 300, 300 CHF, Fr. 12.50, 1'500 Franken -> "300 Franken", "12 Franken 50"."""
    text = _THOUSANDS.sub("", text)
    text = _CURRENCY_BEFORE.sub(lambda m: _speak_amount(m, language), text)
    text = _CURRENCY_AFTER.sub(lambda m: _speak_amount(m, language), text)
    return _PERCENT.sub(lambda m: f"{m.group(1)} {_PERCENT_WORDS[language]}", text)


# --- Law references -------------------------------------------------------------

_LAW_WORDS = {
    # abbreviation (regex) -> spoken word
    "de": {r"Art\.": "Artikel", r"Abs\.": "Absatz", r"lit\.": "Buchstabe"},
    "fr": {r"[Aa]rt\.": "article", r"al\.": "alinéa", r"let\.": "lettre"},
    "it": {r"[Aa]rt\.": "articolo", r"cpv\.": "capoverso", r"lett\.": "lettera"},
    "en": {r"Art\.": "Article", r"para\.": "paragraph"},
}


def law_references(text: str, language: str) -> str:
    """KVG Art. 64 Abs. 2 -> KVG Artikel 64 Absatz 2 (only before a number)."""
    for abbreviation, word in _LAW_WORDS[language].items():
        text = re.sub(rf"(?<!\w){abbreviation}\s?(?=\d)", word + " ", text)
    return text


# --- Abbreviations ----------------------------------------------------------------

_ABBREVIATIONS = {
    "de": {
        "z. B.": "zum Beispiel",
        "d. h.": "das heisst",
        "u. a.": "unter anderem",
        "bzw.": "beziehungsweise",
        "ca.": "circa",
        "inkl.": "inklusive",
        "exkl.": "exklusive",
        "evtl.": "eventuell",
        "usw.": "und so weiter",
        "max.": "maximal",
        "Nr.": "Nummer",
    },
    "fr": {
        "p. ex.": "par exemple",
        "c.-à-d.": "c'est-à-dire",
        "env.": "environ",
        "max.": "maximum",
    },
    "it": {
        "ad es.": "ad esempio",
        "ecc.": "eccetera",
        "ca.": "circa",
        "max.": "massimo",
    },
    "en": {
        "e. g.": "for example",
        "i. e.": "that is",
        "approx.": "approximately",
        "max.": "maximum",
    },
}


def _abbreviation_pattern(abbreviation: str) -> re.Pattern:
    # "z. B." also matches "z.B." and "z. B."
    parts = [re.escape(part) for part in abbreviation.split(" ")]
    return re.compile(r"(?<!\w)" + r"[  ]?".join(parts))


_ABBREVIATION_PATTERNS = {
    language: [(_abbreviation_pattern(short), long) for short, long in table.items()]
    for language, table in _ABBREVIATIONS.items()
}


def abbreviations(text: str, language: str) -> str:
    for pattern, long in _ABBREVIATION_PATTERNS[language]:
        text = pattern.sub(long, text)
    return text


# --- Loanwords ---------------------------------------------------------------------

# Words the model would read the wrong way, written as they are said. In Swiss German
# "Franchise" is said the French way (fʁɑ̃ʃiz); the model said the English "fræntʃaɪz".
# Chosen on 2026-12-04 by the phonemes a recogniser heard (wav2vec2 espeak): "Fronschies"
# came out as "frɔnʃiːs" every time, the closest to French. "Franschiese" sounded German
# (fran-schie-se), "Frangschies" sometimes with a k, and an instruction to say it the
# French way changed nothing. Only the spoken text changes: the chat still shows the word.
_PRONUNCIATIONS = {
    "de": [
        # Also inside words and inflected: Wahlfranchise, Franchisestufe, Franchisen.
        (re.compile(r"([Ff])ranchisen\b"), r"\1ronschiesen"),
        (re.compile(r"([Ff])ranchise"), r"\1ronschies"),
        (re.compile(r"FRANCHISEN\b"), "FRONSCHIESEN"),
        (re.compile(r"FRANCHISE"), "FRONSCHIES"),
    ],
}


def loanwords(text: str, language: str) -> str:
    for pattern, spoken in _PRONUNCIATIONS.get(language, []):
        text = pattern.sub(spoken, text)
    return text


# --- All together ------------------------------------------------------------------


def prepare(text: str, language: str) -> str:
    """The text the TTS model gets: the same content, written as it is spoken."""
    if language not in LANGUAGES:
        raise ValueError(f"language must be one of {LANGUAGES}, not {language!r}")
    text = strip_markdown(text)
    text = phone_numbers(text, language)
    text = around_the_clock(text, language)
    text = amounts(text, language)
    text = law_references(text, language)
    text = abbreviations(text, language)
    text = loanwords(text, language)
    return re.sub(r"\s{2,}", " ", text).strip()
