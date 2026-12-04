"""POST /ask/stream: NDJSON events in order. Run from src/backend: uv run pytest"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import app as app_module
import interactions
import pipeline
import voice
from schemas import Answer

client = TestClient(app_module.app)


@pytest.fixture(autouse=True)
def no_external_services(monkeypatch):
    monkeypatch.setenv("CSS_APP_BACKEND", "apertus")
    monkeypatch.delenv("STT_URL", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)


def stream(data: dict | None = None, **kwargs):
    response = client.post("/ask/stream", data={"language": "de", **(data or {})}, **kwargs)
    events = [json.loads(line) for line in response.text.splitlines() if line.strip()]
    return response, events


def fake_answer(monkeypatch, *sentences: str, fail: bool = False):
    async def answer_stream(question, language, session_id, history=(), document=None):
        for sentence in sentences:
            yield {"type": "sentence", "text": sentence}
        if fail:
            raise pipeline.LLMError("antwort: 503")
        yield {"type": "final", "answer": Answer(text=" ".join(sentences), type="answer", language="de")}

    monkeypatch.setattr(voice, "answer_stream", answer_stream)


def test_sentences_then_the_whole_response(monkeypatch):
    fake_answer(monkeypatch, "Erster Satz.", "Zweiter Satz.")
    response, events = stream({"text": "Was ist die Franchise?"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    assert [event["type"] for event in events] == ["sentence", "sentence", "final"]
    assert [event["text"] for event in events[:2]] == ["Erster Satz.", "Zweiter Satz."]
    body = events[-1]["response"]
    assert body["answer"]["text"] == "Erster Satz. Zweiter Satz."
    assert body["input_type"] == "text"
    assert {"first_sentence_seconds", "answer_seconds", "total_seconds"} <= set(body["timings"])


def test_the_answer_gets_a_turn_id_and_is_recorded_like_one_from_ask(monkeypatch):
    fake_answer(monkeypatch, "Erster Satz.")
    recorded = []
    monkeypatch.setattr(interactions, "record_turn", lambda response, *args: recorded.append(response))
    _, events = stream({"text": "Was ist die Franchise?", "session_id": "s1"})
    body = events[-1]["response"]
    assert body["turn_id"]  # POST /feedback rates the answer by it
    assert [response.turn_id for response in recorded] == [body["turn_id"]]


def test_audio_starts_with_the_transcript(monkeypatch):
    fake_answer(monkeypatch, "Antwort.")
    response, events = stream(files={"audio": ("frage.wav", b"RIFF....", "audio/wav")})
    assert response.status_code == 200
    assert [event["type"] for event in events] == ["transcript", "sentence", "final"]
    assert events[0]["transcript"]["text"]
    assert events[-1]["response"]["input_type"] == "audio"
    assert "stt_seconds" in events[-1]["response"]["timings"]


def test_model_failure_ends_with_an_error_event(monkeypatch):
    fake_answer(monkeypatch, "Erster Satz.", fail=True)
    response, events = stream({"text": "Was ist die Franchise?"})
    assert response.status_code == 200  # the stream had started
    assert [event["type"] for event in events] == ["sentence", "error"]
    assert events[-1]["status"] == 502


def test_input_errors_are_plain_http_errors():
    response, _ = stream()
    assert response.status_code == 422
    response, _ = stream({"history": "kein json", "text": "Hallo"})
    assert response.status_code == 422


def test_needs_the_api_key_when_one_is_set(monkeypatch):
    monkeypatch.setenv("API_KEY", "geheim")
    response, _ = stream({"text": "Hallo"})
    assert response.status_code == 401


def test_without_a_gateway_the_placeholder_is_one_sentence():
    _, events = stream({"text": "Was ist die Franchise?"})
    assert [event["type"] for event in events] == ["sentence", "final"]
    assert events[-1]["response"]["answer"]["text"].startswith("(Platzhalter-Antwort)")


def test_demo_backend_streams_too(monkeypatch):
    monkeypatch.setenv("CSS_APP_BACKEND", "dummy")
    _, events = stream(files={"audio": ("frage.wav", b"RIFF....", "audio/wav")})
    assert events[0]["type"] == "transcript"
    assert events[-1]["type"] == "final"
    assert sum(event["type"] == "sentence" for event in events) > 1
