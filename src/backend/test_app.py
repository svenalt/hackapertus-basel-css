"""API contract tests. Run from src/backend: uv run pytest"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app as app_module

client = TestClient(app_module.app)


@pytest.fixture(autouse=True)
def no_external_services(monkeypatch):
    monkeypatch.delenv("STT_URL", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)


def test_text_question():
    response = client.post("/ask", data={"text": "Was ist die Franchise?"})
    assert response.status_code == 200
    body = response.json()
    assert body["input_type"] == "text"
    assert body["transcript"] is None
    assert body["answer"]["type"] in {"answer", "clarify", "refuse", "refer"}


def test_audio_question():
    response = client.post("/ask", files={"audio": ("frage.wav", b"RIFF....", "audio/wav")})
    assert response.status_code == 200
    body = response.json()
    assert body["input_type"] == "audio"
    assert body["transcript"]["text"]
    assert "stt_seconds" in body["timings"]


def test_browser_form_with_empty_text_and_audio():
    response = client.post(
        "/ask", data={"text": ""}, files={"audio": ("frage.webm", b"\x1aE\xdf\xa3", "audio/webm")}
    )
    assert response.status_code == 200
    assert response.json()["input_type"] == "audio"


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"data": {"text": "   "}},
        {"data": {"text": "Frage"}, "files": {"audio": ("a.wav", b"RIFF", "audio/wav")}},
        {"files": {"audio": ("", b"", "application/octet-stream")}},
    ],
    ids=["nothing", "blank text", "text and audio", "empty file part"],
)
def test_requires_exactly_one_input(kwargs):
    assert client.post("/ask", **kwargs).status_code == 422


def test_rejects_unsupported_language():
    assert client.post("/ask", data={"text": "Frage", "language": "nl"}).status_code == 422


def test_rejects_oversized_audio(monkeypatch):
    monkeypatch.setattr(app_module, "MAX_AUDIO_BYTES", 10)
    response = client.post("/ask", files={"audio": ("a.wav", b"x" * 11, "audio/wav")})
    assert response.status_code == 413


def test_api_key(monkeypatch):
    monkeypatch.setenv("API_KEY", "secret")
    assert client.post("/ask", data={"text": "Frage"}).status_code == 401
    assert client.post("/ask", data={"text": "Frage"}, headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.post("/ask", data={"text": "Frage"}, headers={"X-API-Key": "secret"}).status_code == 200
    assert client.get("/health").status_code == 200


def test_stt_service_down(monkeypatch):
    monkeypatch.setenv("STT_URL", "http://127.0.0.1:9")
    response = client.post("/ask", files={"audio": ("a.wav", b"RIFF", "audio/wav")})
    assert response.status_code == 502


def _fake_stt(monkeypatch, handler):
    """Routes the backend's calls to the STT service to an in-process handler."""
    import httpx

    real_client = httpx.AsyncClient
    monkeypatch.setenv("STT_URL", "http://stt.test")
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    )


def test_audio_forwarded_to_stt_service(monkeypatch):
    import httpx

    def stt(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/transcribe"
        assert b'name="language"' in request.content
        return httpx.Response(200, json={"text": "Wie funktioniert die Franchise?", "language": "de"})

    _fake_stt(monkeypatch, stt)
    response = client.post(
        "/ask", data={"language": "de"}, files={"audio": ("frage.wav", b"RIFF", "audio/wav")}
    )
    assert response.status_code == 200
    assert response.json()["transcript"] == {"text": "Wie funktioniert die Franchise?", "language": "de"}


def test_undecodable_audio_from_stt_service(monkeypatch):
    import httpx

    _fake_stt(monkeypatch, lambda request: httpx.Response(422, json={"detail": "invalid data"}))
    response = client.post("/ask", files={"audio": ("frage.wav", b"garbage", "audio/wav")})
    assert response.status_code == 422
    assert "invalid data" in response.json()["detail"]
