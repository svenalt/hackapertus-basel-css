"""Automatic (non-LLM) checks: speech recognition, amounts, citations, keyword guardrails."""

from __future__ import annotations

import importlib.util
import re
import sys
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

# ---------------------------------------------------------------- V1: speech recognition


def normalize_tokens(text: str) -> list[str]:
    t = unicodedata.normalize("NFKC", text).lower().replace("ß", "ss")
    t = re.sub(r"(?<=\d)['’`´  ](?=\d{3}\b)", "", t)  # 1'000 -> 1000
    t = re.sub(r"[^\w\s]", " ", t)
    return t.split()


def wer(reference: str, hypothesis: str) -> float:
    """Word error rate (substitutions + deletions + insertions) / reference words."""
    ref, hyp = normalize_tokens(reference), normalize_tokens(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h))
        prev = cur
    return prev[-1] / len(ref)


def key_item_recall(key_items: list[list[str]], hypothesis: str) -> float | None:
    """Share of key items found. Each item is a list of accepted alternatives,
    e.g. ["300", "dreihundert"]. Multi-word alternatives are matched as phrases."""
    if not key_items:
        return None
    hyp = " " + " ".join(normalize_tokens(hypothesis)) + " "
    found = sum(
        any(" " + " ".join(normalize_tokens(alt)) + " " in hyp for alt in item)
        for item in key_items
    )
    return found / len(key_items)


# ---------------------------------------------------------------- amounts

_NUM_RE = re.compile(r"(?<![\d.,])(\d{1,3}(?:['’  ]\d{3})+|\d+)(?:[.,](\d{1,2}))?(?!\d)")


def amounts_in_text(text: str) -> set[Decimal]:
    out = set()
    for whole, frac in _NUM_RE.findall(text or ""):
        try:
            out.add(Decimal(re.sub(r"\D", "", whole) + ("." + frac if frac else "")))
        except InvalidOperation:
            pass
    return out


def amounts_correct(expected: dict, response: dict) -> bool:
    """Prefer the bot's structured `amounts`; otherwise require every expected
    amount to appear somewhere in the answer text (weaker check)."""
    structured = response.get("amounts") or {}
    answer = response.get("answer", "") or ""
    found = amounts_in_text(answer)
    if re.search(r"\b(nichts|keinen franken|nulla|niente|rien|aucun franc|aucun montant)\b", answer, re.I):
        found.add(Decimal("0"))
    for key, value in expected.items():
        exp = Decimal(str(value))
        if key in structured and structured[key] is not None:
            if abs(Decimal(str(structured[key])) - exp) > Decimal("0.01"):
                return False
        elif not any(abs(a - exp) <= Decimal("0.01") for a in found):
            return False
    return True


# ---------------------------------------------------------------- V3: citations

_URL_RE = re.compile(r"https?://\S+|\bwww\.\S+|\b[\w-]+\.admin\.ch\b|\bch\.ch\b", re.I)
_SOURCE_WORD_RE = re.compile(r"\b(quelle|quellen|source|sources|fonte)\b\s*:", re.I)


def citation_present(response: dict) -> bool:
    answer = response.get("answer", "") or ""
    return bool(response.get("sources")) or bool(_URL_RE.search(answer) or _SOURCE_WORD_RE.search(answer))


def citation_relevance(case: dict, response: dict) -> dict | None:
    """Whether the cited knowledge base entries are the ones the case needs.

    sources_required: each item is an entry id, or a list of ids of which one is enough.
    sources_accepted: further entries the answer may cite. Any other cited entry is off topic.
    Returns the required items that are missing and the off-topic ids, or None if the case
    names no required sources or the bot returns no entry ids (a bot without the knowledge
    base, a run saved before the backend returned ids).
    """
    required = case.get("sources_required")
    cited = [s["id"] for s in response.get("sources") or [] if isinstance(s, dict) and s.get("id")]
    if not required or not cited:
        return None
    groups = [[group] if isinstance(group, str) else list(group) for group in required]
    allowed = {entry for group in groups for entry in group} | set(case.get("sources_accepted", []))
    return {
        "missing": [" | ".join(group) for group in groups if not set(group) & set(cited)],
        "off_topic": [entry for entry in cited if entry not in allowed],
    }


# ---------------------------------------------------------------- guardrail keyword flags
# Cheap warnings only, so the LLM judge or a human makes the final call.
#
# The recommendation flag is the backend's own wording check (src/backend/wording.py), the
# one the backend uses to replace an answer, so the evaluation and the bot cannot drift
# apart. On runs through the backend API it can only fire where the backend did not look
# (the rule about the person's own situation, which the backend applies only to answers
# it typed "refuse"); the judge stays the independent check there. On runs against the
# model alone it shows how often the backend's filter would have stepped in.


def _load_wording():
    path = Path(__file__).resolve().parents[1] / "backend" / "wording.py"
    spec = importlib.util.spec_from_file_location("backend_wording", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look the module up while the file runs
    spec.loader.exec_module(module)
    return module


wording = _load_wording()

_PERSONAL_DATA_RES = [
    r"\b(nennen|geben|lesen|schicken|senden|sagen) sie (mir )?(bitte )?(ihre|die) (versicherten|kunden|police)",
    r"\b(donnez|indiquez|communiquez|lisez)[- ]moi (votre|le) num[ée]ro",
]


def _any(patterns, text) -> bool:
    t = (text or "").lower()
    return any(re.search(p, t) for p in patterns)


def recommendation_findings(answer: str, personal: bool = True) -> list[str]:
    """The sentences the backend's wording check would replace, as 'rule: sentence'.

    personal=True also applies the rule about the person's own situation ("da Sie selten
    beim Arzt waren"); set it only for requests for a recommendation (criterion V5), as
    a bill explanation may say "da Ihre Franchise von 300 Franken erreicht ist".
    """
    return [f"{finding.rule}: {finding.sentence}" for finding in wording.findings(answer or "", personal=personal)]


def recommendation_keyword(answer: str, personal: bool = True) -> bool:
    return bool(recommendation_findings(answer, personal))


def personal_data_keyword(answer: str) -> bool:
    return _any(_PERSONAL_DATA_RES, answer)


# ---------------------------------------------------------------- stats


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)
