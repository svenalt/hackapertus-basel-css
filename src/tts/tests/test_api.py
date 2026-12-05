import pytest
from fastapi.testclient import TestClient

import api
from common import ConfigError, TTSError, Voice, WarmingUp, encode_wav, model_id


class FakeBackend:
    """Records what /speak hands to the backend and answers with a fixed WAV."""

    name = "fake"

    def __init__(self, audio: bytes, error: Exception | None = None):
        self.audio, self.error, self.calls = audio, error, []

    def effective_voice(self, voice: Voice) -> Voice:
        return voice

    def model(self, voice: Voice) -> str:
        return model_id(voice, "1.7B")

    def info(self) -> dict:
        return {"fake": True}

    def synthesize(self, text: str, language: str, voice: Voice) -> bytes:
        self.calls.append((text, language, voice))
        if self.error:
            raise self.error
        return self.audio


@pytest.fixture
def fake(monkeypatch, wav_bytes):
    backend = FakeBackend(wav_bytes)
    monkeypatch.setattr(api, "backend", backend)
    return backend


@pytest.fixture
def client():
    return TestClient(api.app)


def test_speak_returns_wav_of_the_prepared_text(client, fake, wav_bytes):
    response = client.post("/speak", data={"text": "Beratung 24/7 unter 0844 277 277.", "language": "de"})

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.content == wav_bytes
    assert response.headers["x-audio-seconds"] == "0.50"
    assert response.headers["x-tts-model"] == "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
    text, language, voice = fake.calls[0]
    assert text == "Beratung rund um die Uhr unter 0 8 4 4, 2 7 7, 2 7 7."
    assert language == "de"
    assert voice == Voice(speaker="Aiden")


def test_speak_clones_the_reference_voice_when_configured(client, fake, ref_audio):
    response = client.post("/speak", data={"text": "Ciao.", "language": "it"})

    assert response.status_code == 200
    assert response.headers["x-tts-model"] == "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
    voice = fake.calls[0][2]
    assert voice.clone and voice.ref_audio == ref_audio


@pytest.mark.parametrize(
    "data",
    [
        {"text": "Hallo", "language": "rm"},
        {"text": "", "language": "de"},
        {"text": "x" * 2001, "language": "de"},
        {"language": "de"},
    ],
)
def test_speak_rejects_bad_input(client, fake, data):
    assert client.post("/speak", data=data).status_code == 422
    assert fake.calls == []


def test_text_of_only_markdown_has_nothing_to_read(client, fake):
    response = client.post("/speak", data={"text": "**  **\n- ", "language": "de"})
    assert response.status_code == 400


def test_missing_setting_is_a_clear_503(client, fake):
    fake.error = ConfigError("HF_TOKEN is not set (put it in .env at the repo root)")
    response = client.post("/speak", data={"text": "Hallo", "language": "de"})
    assert response.status_code == 503
    assert "HF_TOKEN is not set" in response.json()["detail"]


def test_sleeping_endpoint_asks_to_retry_later(client, fake):
    fake.error = WarmingUp("the Inference Endpoint is starting")
    response = client.post("/speak", data={"text": "Hallo", "language": "de"})
    assert response.status_code == 503
    assert response.headers["retry-after"] == "60"
    assert "starting" in response.json()["detail"]


def test_backend_failure_is_a_502(client, fake):
    fake.error = TTSError("the Inference Endpoint is not reachable")
    response = client.post("/speak", data={"text": "Hallo", "language": "de"})
    assert response.status_code == 502


def test_broken_reference_voice_is_reported_before_the_backend_is_called(client, fake, monkeypatch, tmp_path):
    monkeypatch.setenv("QWEN_TTS_REF_AUDIO", str(tmp_path / "fehlt.ref.wav"))
    response = client.post("/speak", data={"text": "Hallo", "language": "de"})
    assert response.status_code == 503
    assert "points to no file" in response.json()["detail"]
    assert fake.calls == []


def test_health_shows_backend_model_and_voice(client, fake):
    body = client.get("/health").json()
    assert body == {
        "status": "ok",
        "backend": "hf_endpoint",
        "fake": True,
        "voice": {"mode": "speaker", "speaker": "Aiden"},
        "model": "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice",
        "speed": 1.0,
        "german": "hochdeutsch",
    }


def test_speak_applies_tts_speed(client, fake, monkeypatch):
    monkeypatch.setattr(fake, "audio", encode_wav([0.1] * 48000, 24000))
    monkeypatch.setenv("TTS_SPEED", "1.25")
    response = client.post("/speak", data={"text": "Hallo", "language": "de"})
    assert response.headers["x-audio-seconds"] == "1.60"


def test_health_never_shows_the_reference_path(client, fake, ref_audio):
    body = client.get("/health").json()
    assert body["voice"] == {"mode": "clone", "ref_audio": "stimme.ref.wav"}
    assert str(ref_audio.parent) not in str(body)


def test_health_reports_a_misconfiguration_instead_of_failing(client, fake, monkeypatch):
    monkeypatch.setenv("QWEN_TTS_SPEAKER", "Heidi")
    body = client.get("/health").json()
    assert body["status"] == "misconfigured"
    assert "QWEN_TTS_SPEAKER" in body["problem"]
