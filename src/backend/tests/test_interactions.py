"""Interaction records and ratings. Run from src/backend: uv run pytest"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import app as app_module
import interactions
import knowledge
from schemas import Answer, Calculation, Source

client = TestClient(app_module.app)

QUESTION = "Zahlt die Grundversicherung meine Zahnspange?"
ANSWER_TEXT = "Dazu liegen mir keine gesicherten Informationen vor."


@pytest.fixture(autouse=True)
def no_external_services(monkeypatch):
    monkeypatch.setenv("CSS_APP_BACKEND", "apertus")
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("INTERACTION_LOG_DIR", raising=False)


@pytest.fixture
def log_dir(tmp_path, monkeypatch):
    """Recording switched on; the folder is created by the first record."""
    folder = tmp_path / "interactions"
    monkeypatch.setenv("INTERACTION_LOG_DIR", str(folder))
    return folder


def records(folder) -> list[dict]:
    return [json.loads(line) for file in sorted(folder.glob("*.jsonl")) for line in file.read_text().splitlines()]


def answer_with(monkeypatch, result: Answer) -> None:
    async def answer(question, language, session_id, history, document=None):
        return result

    monkeypatch.setattr(app_module.pipeline, "answer", answer)


def ask(**data):
    return client.post("/ask", data={"language": "de", "text": QUESTION, **data})


def test_nothing_is_written_unless_switched_on(monkeypatch):
    def no_file(*args, **kwargs):
        raise AssertionError("a record was written without INTERACTION_LOG_DIR")

    monkeypatch.setattr(interactions, "open", no_file, raising=False)
    response = ask()
    assert response.status_code == 200
    assert response.json()["turn_id"]
    assert client.post("/feedback", json={"turn_id": response.json()["turn_id"], "rating": "up"}).status_code == 204


def test_answer_leaves_a_record_of_what_the_voicebot_did(log_dir, monkeypatch):
    monkeypatch.setenv("LLM_NAME", "apertus-test")
    handover = Answer(
        text=ANSWER_TEXT,
        type="refer",
        language="de",
        sources=[Source(id="css-kontakt", title="Kontakt", excerpt="Das Kundencenter der CSS")],
        uncertainty="Nur allgemeine Informationen.",
        next_step="Wenden Sie sich an das Kundencenter.",
        guardrails=["out_of_scope"],
        topic="leistungsumfang",
    )
    answer_with(monkeypatch, handover)
    history = json.dumps([{"role": "user", "text": "Guten Tag"}, {"role": "assistant", "text": "Grüezi"}])
    response = ask(session_id="7f3c", history=history, language="fr")
    assert response.status_code == 200

    (record,) = records(log_dir)
    assert record.pop("time")
    assert record.pop("timings").keys() == {"answer_seconds", "total_seconds"}
    version = record.pop("version")
    assert version["model"] == "apertus-test"
    assert version["prompts"] and version["knowledge_base"]
    assert record == {
        "event": "turn",
        "turn_id": response.json()["turn_id"],
        "session_id": "7f3c",
        "app_language": "fr",
        "language": "de",
        "input_type": "text",
        "document": None,
        "earlier_turns": 2,
        "type": "refer",
        "topic": "leistungsumfang",
        "guardrails": ["out_of_scope"],
        "sources": ["css-kontakt"],
        "calculation": False,
    }


def test_record_holds_no_text_of_the_conversation(log_dir, monkeypatch):
    calculation = Calculation(
        invoice_chf=1000,
        deductible_chf=300,
        deductible_paid_before_chf=0,
        copay_paid_before_chf=0,
        copay_cap_chf=700,
        deductible_part_chf=300,
        copay_part_chf=70,
        insured_pays_chf=370,
        insurer_pays_chf=630,
        assumptions=["adult"],
    )
    answer_with(
        monkeypatch,
        Answer(
            text=ANSWER_TEXT,
            type="answer",
            language="de",
            sources=[Source(id="franchise", title="Franchise", excerpt="Die Franchise ist ein fester Jahresbetrag.")],
            uncertainty="Vereinfachtes Beispiel.",
            next_step="Fragen Sie das Kundencenter.",
            calculation=calculation,
        ),
    )
    history = json.dumps([{"role": "user", "text": "Meine Versichertennummer ist 100.000.001"}])
    assert ask(history=history).status_code == 200

    written = "".join(file.read_text() for file in log_dir.glob("*.jsonl"))
    for text in (QUESTION, "Zahnspange", ANSWER_TEXT, "Versichertennummer", "100.000.001", "fester Jahresbetrag",
                 "Vereinfachtes", "Kundencenter", "370"):
        assert text not in written
    assert records(log_dir)[0]["calculation"] is True


def test_each_answer_has_its_own_turn_id(log_dir):
    first, second = ask().json()["turn_id"], ask().json()["turn_id"]
    assert first != second
    assert [record["turn_id"] for record in records(log_dir)] == [first, second]


def test_version_follows_the_knowledge_base(tmp_path, monkeypatch):
    entry = "---\nid: franchise\ntitle: Franchise\nsource: KVV\nurl: https://example.org\nstand: 2026\n---\n{text}\n"

    def version_with(text: str) -> dict:
        (tmp_path / "franchise.md").write_text(entry.format(text=text), encoding="utf-8")
        knowledge.entries.cache_clear()
        return interactions.version()

    monkeypatch.setenv("KB_DIR", str(tmp_path))
    try:
        before = version_with("Die Franchise ist ein fester Jahresbetrag.")
        same = version_with("Die Franchise ist ein fester Jahresbetrag.")
        after = version_with("Die Franchise ist der feste Jahresbetrag, den Versicherte selbst zahlen.")
    finally:
        knowledge.entries.cache_clear()
    assert before == same
    assert before["knowledge_base"] != after["knowledge_base"]
    assert before["prompts"] == after["prompts"]


def test_health_names_the_version():
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["version"] == interactions.version()


def test_rating_is_recorded_with_the_turn_it_rates(log_dir):
    turn_id = ask().json()["turn_id"]
    rating = {"turn_id": turn_id, "rating": "down", "reason": "wrong", "comment": "  Der Betrag stimmt\nnicht. "}
    assert client.post("/feedback", json=rating).status_code == 204

    turn, feedback = records(log_dir)
    assert feedback.pop("time")
    assert feedback == {
        "event": "feedback",
        "turn_id": turn["turn_id"],
        "rating": "down",
        "reason": "wrong",
        "comment": "Der Betrag stimmt nicht.",
        "comment_removed": {},
    }


def test_rating_without_reason_and_comment(log_dir):
    assert client.post("/feedback", json={"turn_id": "7f3c", "rating": "up"}).status_code == 204
    (feedback,) = records(log_dir)
    assert (feedback["rating"], feedback["reason"], feedback["comment"]) == ("up", None, None)
    # Question and answer are kept only when the app sends them: the person agreed to share them.
    assert "shared" not in feedback


def test_shared_question_and_answer_are_kept_with_the_rating(log_dir):
    rating = {"turn_id": "7f3c", "rating": "down", "reason": "no_answer", "question": QUESTION, "answer": ANSWER_TEXT}
    assert client.post("/feedback", json=rating).status_code == 204
    (feedback,) = records(log_dir)
    assert (feedback["rating"], feedback["reason"], feedback["comment"]) == ("down", "no_answer", None)
    assert feedback["shared"] == {
        "question": QUESTION,
        "question_removed": {},
        "answer": ANSWER_TEXT,
        "answer_removed": {},
    }


@pytest.mark.parametrize(
    "rating",
    [
        {"rating": "up"},
        {"turn_id": "", "rating": "up"},
        {"turn_id": "7f3c"},
        {"turn_id": "7f3c", "rating": "maybe"},
        {"turn_id": "7f3c", "rating": "down", "reason": "rude"},
        {"turn_id": "7f3c", "rating": "down", "comment": "x" * 501},
        {"turn_id": "x" * 101, "rating": "up"},
        {"turn_id": "7f3c", "rating": "down", "question": "x" * 4001, "answer": "y"},
        {"turn_id": "7f3c", "rating": "down", "question": "x", "answer": "y" * 4001},
    ],
    ids=[
        "no turn",
        "empty turn",
        "no rating",
        "unknown rating",
        "unknown reason",
        "comment too long",
        "turn id too long",
        "shared question too long",
        "shared answer too long",
    ],
)
def test_rejects_an_invalid_rating(log_dir, rating):
    assert client.post("/feedback", json=rating).status_code == 422
    assert not log_dir.exists()


def test_rating_needs_the_api_key(log_dir, monkeypatch):
    monkeypatch.setenv("API_KEY", "secret")
    rating = {"turn_id": "7f3c", "rating": "up"}
    assert client.post("/feedback", json=rating).status_code == 401
    assert not log_dir.exists()
    assert client.post("/feedback", json=rating, headers={"X-API-Key": "secret"}).status_code == 204
    assert len(records(log_dir)) == 1


def test_failed_write_does_not_cost_the_answer(tmp_path, monkeypatch):
    blocker = tmp_path / "a-file"
    blocker.write_text("not a folder")
    monkeypatch.setenv("INTERACTION_LOG_DIR", str(blocker / "interactions"))
    response = ask()
    assert response.status_code == 200
    assert client.post("/feedback", json={"turn_id": response.json()["turn_id"], "rating": "up"}).status_code == 204
