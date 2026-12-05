"""CSS_APP_BACKEND=dummy: scripted demo answers. Run from src/backend: uv run pytest"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import app as app_module
import demo
import documents
import pipeline

client = TestClient(app_module.app)


def post(data: dict | None = None, **kwargs):
    return client.post("/ask", data={"language": "de", **(data or {})}, **kwargs)


@pytest.fixture(autouse=True)
def dummy_backend(monkeypatch):
    monkeypatch.delenv("CSS_APP_BACKEND", raising=False)  # dummy is the default
    monkeypatch.delenv("API_KEY", raising=False)
    # Neither speech recognition nor the language model may be called.
    monkeypatch.setenv("STT_URL", "http://127.0.0.1:9")

    async def no_model(*args, **kwargs):
        raise AssertionError("the dummy backend must not call the language model")

    monkeypatch.setattr(pipeline, "answer", no_model)

    async def no_reading(*args, **kwargs):
        raise AssertionError("the dummy backend must not read documents")

    monkeypatch.setattr(documents, "read", no_reading)


def test_dummy_is_the_default(monkeypatch):
    assert pipeline.backend() == "dummy"
    monkeypatch.setenv("CSS_APP_BACKEND", " Apertus ")
    assert pipeline.backend() == "apertus"


def test_unknown_backend_is_an_error(monkeypatch):
    monkeypatch.setenv("CSS_APP_BACKEND", "gpt")
    with pytest.raises(ValueError, match="dummy, apertus, claude"):
        pipeline.backend()


@pytest.mark.parametrize(
    ("in_container", "anthropic_key", "llm_key", "expected"),
    [
        (False, None, None, "claude"),
        (True, "sk-test", None, "claude"),
        (True, None, "llm-test", "apertus"),
        (True, None, None, "dummy"),
    ],
    ids=["outside-container", "container-with-anthropic-key", "container-llm-key", "container-no-keys"],
)
def test_claude_in_container_without_key_falls_back(monkeypatch, in_container, anthropic_key, llm_key, expected):
    monkeypatch.setenv("CSS_APP_BACKEND", "claude")
    for name, value in [("CSS_APP_IN_CONTAINER", "1" if in_container else None),
                        ("ANTHROPIC_API_KEY", anthropic_key), ("LLM_API_KEY", llm_key)]:
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    assert pipeline.backend() == expected


def test_script_question_gets_the_script_answer():
    item = demo.DEMO_SCRIPT[1]
    response = post({"text": item.question.upper()})
    assert response.status_code == 200
    answer = response.json()["answer"]
    assert answer["text"] == item.answer
    assert answer["type"] == "answer"


def test_hotline_answer_is_the_medical_handover():
    response = post({"text": demo.DEMO_SCRIPT[0].question})
    assert response.json()["answer"]["type"] == "refer"
    # The frontend offers the medical advice line only for this guardrail.
    assert response.json()["answer"]["guardrails"] == ["medical_referral"]


def test_other_question_gets_the_fallback_answer():
    response = post({"text": "Was kostet die Franchise?"})
    assert response.status_code == 200
    assert response.json()["answer"] == {
        "text": demo.FALLBACK_ANSWER,
        "type": "answer",
        "language": "de",
        "sources": [],
        "uncertainty": None,
        "next_step": None,
        "calculation": None,
        "guardrails": [],
        "topic": None,
    }


def test_spoken_questions_play_the_script_in_order():
    history = []
    for item in [*demo.DEMO_SCRIPT, demo.DEMO_SCRIPT[0]]:
        response = post(
            {"history": json.dumps(history)}, files={"audio": ("frage.webm", b"\x1aE\xdf\xa3", "audio/webm")}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["input_type"] == "audio"
        assert body["transcript"]["text"] == item.question
        assert body["answer"]["text"] == item.answer
        assert "stt_seconds" not in body["timings"]
        history += [{"role": "user", "text": item.question}, {"role": "assistant", "text": item.answer}]


@pytest.mark.parametrize(
    ("upload", "kind"),
    [(("rechnung.pdf", b"%PDF-1.7 ...", "application/pdf"), "pdf"), (("foto.jpg", b"\xff\xd8\xff", "image/jpeg"), "image")],
    ids=["pdf", "photo"],
)
def test_document_is_acknowledged_not_read(monkeypatch, upload, kind):
    # Even with the gateway configured, a photo must not be sent to it.
    monkeypatch.setenv("LLM_BASE_URL", "http://llm.test")
    response = post({"text": "Was zahle ich bei dieser Rechnung?"}, files={"document": upload})
    assert response.status_code == 200
    body = response.json()
    assert body["document"] == {
        "filename": upload[0],
        "kind": kind,
        "pages": 1,
        "pages_total": None,
        "text": demo.DOCUMENT_PLACEHOLDER,
        "truncated": False,
    }
    assert body["answer"]["text"] == f"{demo.DOCUMENT_RECEIVED} {demo.FALLBACK_ANSWER}"
    assert "document_seconds" not in body["timings"]


def test_answer_without_document_has_no_acknowledgement():
    response = post({"text": demo.DEMO_SCRIPT[2].question})
    assert response.json()["document"] is None
    assert response.json()["answer"]["text"] == demo.DEMO_SCRIPT[2].answer
