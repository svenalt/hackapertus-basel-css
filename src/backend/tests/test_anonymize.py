"""Anonymization before a text is stored. Run from src/backend: uv run pytest

The model runs as a stand-in, so the tests need neither the anonymize extra nor
a download. test_with_the_model runs the real one on anonymize_cases.json when
the extra is installed and PII_MODEL names it.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import anonymize
import app as app_module

client = TestClient(app_module.app)
REAL_MODEL = os.environ.get("PII_MODEL")  # read before the fixtures unset it
CASES = json.loads((Path(__file__).parent / "anonymize_cases.json").read_text())["cases"]


class FakeGliner2:
    """Answers like GLiNER2.extract_entities with include_confidence and include_spans."""

    def __init__(self):
        self.entities: dict[str, tuple[str, float]] = {}
        self.calls: list[str] = []

    def extract_entities(self, text, labels, threshold, include_confidence, include_spans):
        self.calls.append(text)
        found = {label: [] for label in labels}
        for words, (label, score) in self.entities.items():
            start = text.find(words)
            if start >= 0:
                found[label].append({"text": words, "confidence": score, "start": start, "end": start + len(words)})
        return {"entities": found}


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    monkeypatch.delenv("PII_MODEL", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("INTERACTION_LOG_DIR", raising=False)


@pytest.fixture
def model(monkeypatch):
    """PII_MODEL set, with a stand-in for the model."""
    fake = FakeGliner2()
    monkeypatch.setenv("PII_MODEL", "fake")
    monkeypatch.setattr(anonymize, "_model", lambda name: fake)
    return fake


def redacted(text):
    return anonymize.anonymize(text)[0]


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("Die Antwort war unklar.", "Die Antwort war unklar."),
        # Swiss formats
        ("AHV 756.1234.5678.97", "AHV [AHV_NUMBER]"),
        ("AHV 756 1234 5678 97", "AHV [AHV_NUMBER]"),
        ("IBAN CH93 0076 2011 6238 5295 7", "IBAN [IBAN]"),
        ("Rufen Sie mich an: +41 79 123 45 67.", "Rufen Sie mich an: [PHONE_NUMBER]."),
        ("Tel. 079 123 45 67", "Tel. [PHONE_NUMBER]"),
        ("0791234567", "[PHONE_NUMBER]"),
        ("Schreiben Sie an anna.demo@example.ch", "Schreiben Sie an [EMAIL]"),
        # A number after a word for one, also shorter than six digits
        ("Meine Policennummer ist 12345, bitte prüfen.", "Meine Policennummer ist [ID_NUMBER], bitte prüfen."),
        ("Versicherten-Nr. 4711", "Versicherten-Nr. [ID_NUMBER]"),
        ("mon numéro d'assurée est 4711.", "mon numéro d'assurée est [ID_NUMBER]."),
        ("numero di polizza: 4711", "numero di polizza: [ID_NUMBER]"),
        ("my policy number is 4711", "my policy number is [ID_NUMBER]"),
        ("Bahnhofstrasse Nr. 12", "Bahnhofstrasse Nr. 12"),
        # Any run of six or more digits
        ("Meine Nummer ist 100.000.001, bitte prüfen.", "Meine Nummer ist [ID_NUMBER], bitte prüfen."),
        ("Geboren am 12.03.1985", "Geboren am [ID_NUMBER]"),
        # A name after a word that announces one
        ("Mein Name ist Peter Gerber, danke.", "Mein Name ist [PERSON], danke."),
        ("Ich heisse Reto und wohne hier.", "Ich heisse [PERSON] und wohne hier."),
        ("Frau Keller hat es anders erklärt.", "Frau [PERSON] hat es anders erklärt."),
        ("Dr. med. Sabine Frei hat es verschrieben.", "Dr. med. [PERSON] hat es verschrieben."),
        ("Je m'appelle Marie-Claire Favre.", "Je m'appelle [PERSON]."),
        ("Monsieur de Weck a appelé.", "Monsieur de Weck a appelé."),
        ("Monsieur Rochat a appelé.", "Monsieur [PERSON] a appelé."),
        ("Sono la signora Bernasconi.", "Sono la signora [PERSON]."),
        ("My name is John Smith.", "My name is [PERSON]."),
        # A place where the person lives, a hospital
        ("Ich wohne in Wettingen und zahle zu viel.", "Ich wohne in [CITY] und zahle zu viel."),
        ("J'habite à La Chaux-de-Fonds.", "J'habite à [CITY]."),
        ("Ich wurde im Spital Sion am Knie operiert.", "Ich wurde im Spital [PLACE] am Knie operiert."),
        ("une facture de l'hôpital de Martigny", "une facture de l'hôpital de [PLACE]"),
        # Terms of the insurance stay, also after a cue word.
        ("Ich wohne in der Schweiz.", "Ich wohne in der Schweiz."),
        ("Franchise 2500, Rechnung 1'000 Franken im Jahr 2026", "Franchise 2500, Rechnung 1'000 Franken im Jahr 2026"),
        ("Der Selbstbehalt von 700 Franken fehlt.", "Der Selbstbehalt von 700 Franken fehlt."),
        # Without PII_MODEL, a name without a cue word stays.
        ("Anna Muster war am Telefon.", "Anna Muster war am Telefon."),
        ("   ", None),
        (None, None),
    ],
)
def test_rules(text, kept):
    assert redacted(text) == kept


def test_counts_per_label():
    assert anonymize.anonymize("079 123 45 67 oder 078 765 43 21, AHV 756.1234.5678.97") == (
        "[PHONE_NUMBER] oder [PHONE_NUMBER], AHV [AHV_NUMBER]",
        {"PHONE_NUMBER": 2, "AHV_NUMBER": 1},
    )


def test_the_union_of_rules_and_model(model):
    model.entities = {"Anna Müller": ("full_name", 0.99), "Rue du Rhône 12": ("street_address", 0.99)}
    text = "Ich bin Anna Müller, AHV 756.1234.5678.97, Rue du Rhône 12, Spital Sion"
    assert anonymize.anonymize(text) == (
        "Ich bin [FULL_NAME], AHV [AHV_NUMBER], [STREET_ADDRESS], Spital [PLACE]",
        {"FULL_NAME": 1, "AHV_NUMBER": 1, "STREET_ADDRESS": 1, "PLACE": 1},
    )


@pytest.mark.parametrize(
    ("label", "score", "removed"),
    [
        ("city", 0.35, True),
        ("city", 0.34, False),
        ("first_name", 0.49, False),
        ("first_name", 0.5, True),
        ("country", 0.45, False),
    ],
)
def test_name_labels_need_more_confidence(model, label, score, removed):
    model.entities = {"Wettingen": (label, score)}
    assert (redacted("Wie ist es in Wettingen?") != "Wie ist es in Wettingen?") is removed


@pytest.mark.parametrize("term", ["myCSS", "Helsana", "Swica", "Medgate", "LAMal", "Schweiz"])
def test_terms_of_the_insurance_are_kept(model, term):
    model.entities = {term: ("username", 0.95)}
    assert redacted(f"Die Antwort zu {term} war gut.") == f"Die Antwort zu {term} war gut."


def test_a_span_with_more_than_a_kept_term_is_replaced(model):
    model.entities = {"AHV 756.1234.5678.97": ("national_id_number", 0.99)}
    assert redacted("Meine AHV 756.1234.5678.97") == "Meine [NATIONAL_ID_NUMBER]"


def test_the_model_sees_the_original_text(model):
    redacted("Versichertennummer 100.000.001")
    assert model.calls == ["Versichertennummer 100.000.001"]


@pytest.mark.parametrize(
    ("entities", "kept"),
    [
        # A name in a name, two spans from the same start, a model span over a rule span.
        ({"Dr. Peter Huber": ("person", 0.9), "Peter": ("first_name", 0.9)}, "Arzt [PERSON], Nr. [ID_NUMBER] fehlt."),
        ({"Dr. Peter": ("first_name", 0.9), "Dr. Peter Huber": ("person", 0.9)}, "Arzt [PERSON], Nr. [ID_NUMBER] fehlt."),
        ({"Nr. 100.000.001": ("account_id", 0.9)}, "Arzt Dr. [PERSON], [ACCOUNT_ID] fehlt."),
        ({"Huber, Nr. 100": ("last_name", 0.9)}, "Arzt Dr. [PERSON] fehlt."),
    ],
    ids=["inside", "same start", "around a rule", "into a rule"],
)
def test_overlapping_spans_are_replaced_whole(model, entities, kept):
    model.entities = entities
    assert redacted("Arzt Dr. Peter Huber, Nr. 100.000.001 fehlt.") == kept


def test_a_rule_names_a_span_before_the_model(model):
    model.entities = {"756.1234.5678.97": ("national_id_number", 0.99)}
    assert redacted("AHV 756.1234.5678.97") == "AHV [AHV_NUMBER]"


def test_the_model_names_a_number_before_the_last_rule(model):
    model.entities = {"100.000.001": ("sensitive_account_id", 0.9)}
    assert redacted("Nummer 100.000.001") == "Nummer [SENSITIVE_ACCOUNT_ID]"


def test_long_text_goes_in_pieces_without_losing_a_name(model):
    model.entities = {"Anna Muster": ("full_name", 0.99)}
    text = "Die Antwort zur Franchise war leider nicht ganz klar. " * 40 + "Anna Muster"
    assert redacted(text).endswith("[FULL_NAME]")
    assert len(model.calls) > 1
    assert all(len(piece) <= anonymize._CHUNK_CHARS for piece in model.calls)
    assert "".join(model.calls) == text


def test_chunks_cover_the_text():
    text = ("Satz mit Wörtern. " * 200) + "x" * 2000
    pieces = anonymize._chunks(text)
    assert "".join(piece for _, piece in pieces) == text
    assert all(text[offset : offset + len(piece)] == piece for offset, piece in pieces)
    assert all(len(piece) <= anonymize._CHUNK_CHARS for _, piece in pieces)


def test_a_failing_model_keeps_nothing(model, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("out of memory")

    monkeypatch.setattr(model, "extract_entities", broken)
    assert anonymize.anonymize("Ich bin Anna Muster.") == (None, {})


def test_load_without_the_library_fails_at_startup(monkeypatch):
    monkeypatch.setenv("PII_MODEL", "fastino/gliner2-privacy-filter-PII-multi")

    def missing(name):
        raise ImportError("No module named 'gliner2'")

    monkeypatch.setattr(anonymize, "_model", missing)
    with pytest.raises(RuntimeError, match="uv sync --extra anonymize"):
        anonymize.load()


def test_load_without_pii_model_does_nothing(monkeypatch):
    monkeypatch.setattr(anonymize, "_model", lambda name: pytest.fail("no model without PII_MODEL"))
    anonymize.load()


def test_rating_comment_is_anonymized_before_it_is_written(model, tmp_path, monkeypatch):
    monkeypatch.setenv("INTERACTION_LOG_DIR", str(tmp_path))
    model.entities = {"Anna Muster": ("full_name", 0.99)}
    rating = {"turn_id": "7f3c", "rating": "down", "comment": "Anna Muster, Nummer 100.000.001: falsch."}
    assert client.post("/feedback", json=rating).status_code == 204
    written = next(tmp_path.glob("*.jsonl")).read_text()
    assert "Anna" not in written and "100.000.001" not in written
    record = json.loads(written)
    assert record["comment"] == "[FULL_NAME], Nummer [ID_NUMBER]: falsch."
    assert record["comment_removed"] == {"FULL_NAME": 1, "ID_NUMBER": 1}


def test_rating_is_kept_without_comment_when_the_model_fails(model, tmp_path, monkeypatch):
    monkeypatch.setenv("INTERACTION_LOG_DIR", str(tmp_path))
    monkeypatch.setattr(anonymize, "_model", lambda name: (_ for _ in ()).throw(OSError("model not found")))
    rating = {"turn_id": "7f3c", "rating": "up", "comment": "Danke, Anna Muster"}
    assert client.post("/feedback", json=rating).status_code == 204
    record = json.loads(next(tmp_path.glob("*.jsonl")).read_text())
    assert (record["rating"], record["comment"], record["comment_removed"]) == ("up", None, {})


def test_shared_question_and_answer_are_anonymized_before_they_are_written(model, tmp_path, monkeypatch):
    monkeypatch.setenv("INTERACTION_LOG_DIR", str(tmp_path))
    model.entities = {"Anna Muster": ("full_name", 0.99)}
    rating = {
        "turn_id": "7f3c",
        "rating": "down",
        "reason": "wrong",
        "question": "Ich bin Anna Muster, Policennummer 12345. Was zahle ich bei 2'000 Franken Franchise?",
        "answer": "Guten Tag Anna Muster.\nSie tragen die ersten 2'000 Franken selbst.",
    }
    assert client.post("/feedback", json=rating).status_code == 204
    written = next(tmp_path.glob("*.jsonl")).read_text()
    assert "Anna" not in written and "12345" not in written
    assert json.loads(written)["shared"] == {
        "question": "Ich bin [FULL_NAME], Policennummer [ID_NUMBER]. Was zahle ich bei 2'000 Franken Franchise?",
        "question_removed": {"FULL_NAME": 1, "ID_NUMBER": 1},
        "answer": "Guten Tag [FULL_NAME]. Sie tragen die ersten 2'000 Franken selbst.",
        "answer_removed": {"FULL_NAME": 1},
    }


def test_rating_is_kept_without_the_shared_text_when_the_model_fails(model, tmp_path, monkeypatch):
    monkeypatch.setenv("INTERACTION_LOG_DIR", str(tmp_path))
    monkeypatch.setattr(anonymize, "_model", lambda name: (_ for _ in ()).throw(OSError("model not found")))
    rating = {"turn_id": "7f3c", "rating": "down", "question": "Ich bin Anna Muster.", "answer": "Guten Tag."}
    assert client.post("/feedback", json=rating).status_code == 204
    written = next(tmp_path.glob("*.jsonl")).read_text()
    assert "Anna" not in written and "Guten Tag" not in written
    record = json.loads(written)
    assert record["rating"] == "down"
    assert record["shared"] == {"question": None, "question_removed": {}, "answer": None, "answer_removed": {}}


def test_cases_are_well_formed():
    for case in CASES:
        for words in case["identifying"] + case["keep"]:
            assert words in case["text"], words


@pytest.mark.skipif(not REAL_MODEL, reason="needs PII_MODEL and the anonymize extra")
@pytest.mark.parametrize("case", CASES, ids=lambda case: case["text"][:40])
def test_with_the_model(monkeypatch, case):
    """Everything identifying goes, and the words of the insurance stay."""
    monkeypatch.setenv("PII_MODEL", REAL_MODEL)
    kept = redacted(case["text"])
    assert not [words for words in case["identifying"] if words in kept], kept
    assert not [word for word in case["keep"] if word not in kept], kept
