"""The Swiss German voice (Orpheus): token handling, the endpoint backend, routing by language.
No model, no network: the endpoint is an HTTP mock, the API gets fakes."""

import base64
import json

import httpx
import pytest
from fastapi.testclient import TestClient

import api
import orpheus_tts
from common import ConfigError, WarmingUp

handler = orpheus_tts._handler_module()

# --- Token handling of the handler ---------------------------------------------------------


def frame(codes):
    """One frame of 7 codes as the model writes them: offset per position and overall."""
    return [handler.AUDIO_OFFSET + k * handler.CODEBOOK + code for k, code in enumerate(codes)]


def test_audio_codes_start_after_the_last_start_of_audio_and_drop_the_end():
    generated = [5, handler.START_OF_AUDIO, 9, handler.START_OF_AUDIO, *frame([1] * 7), 99999, handler.END_OF_AUDIO]
    codes = handler.audio_codes(generated)
    assert len(codes) == 7  # the stray token after the frame is cut to whole frames
    assert codes[0] == 1


def test_snac_layers_deinterleave_seven_codes_per_frame():
    codes = handler.audio_codes(frame([10, 11, 12, 13, 14, 15, 16]) + frame([20, 21, 22, 23, 24, 25, 26]))
    layer_1, layer_2, layer_3 = handler.snac_layers(codes)
    assert layer_1 == [10, 20]
    assert layer_2 == [11, 14, 21, 24]
    assert layer_3 == [12, 13, 15, 16, 22, 23, 25, 26]


def test_snac_layers_skip_a_frame_with_a_code_out_of_its_codebook():
    broken = frame([1] * 7)
    broken[3] += handler.CODEBOOK  # lands in the next position's range
    layer_1, _, _ = handler.snac_layers(handler.audio_codes(broken + frame([2] * 7)))
    assert layer_1 == [2]


def test_split_text_keeps_sentences_together_up_to_the_limit():
    text = "Erster Satz. Zweiter Satz! " + "Ein langer Satz, " * 20 + "fertig."
    pieces = handler.split_text(text, limit=60)
    assert pieces[0].startswith("Erster Satz. Zweiter Satz! Ein langer Satz,")
    assert all(len(piece) <= 60 for piece in pieces)
    assert " ".join(pieces).replace("  ", " ") == " ".join(text.split())


# --- Endpoint backend ----------------------------------------------------------------------


@pytest.fixture
def orpheus_settings(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_test")
    monkeypatch.setenv("HF_ORPHEUS_ENDPOINT_URL", "https://orpheus.endpoints.huggingface.cloud")


def endpoint(handler_function):
    return orpheus_tts.EndpointBackend(httpx.Client(transport=httpx.MockTransport(handler_function)))


def test_endpoint_sends_text_and_voice(orpheus_settings, wav_bytes, monkeypatch):
    monkeypatch.setenv("ORPHEUS_VOICE", "Leo")
    seen = {}

    def answer(request):
        seen.update(json.loads(request.content), auth=request.headers["Authorization"])
        return httpx.Response(200, json={"audio": base64.b64encode(wav_bytes).decode()})

    assert endpoint(answer).synthesize("Grüezi mitenand.", "de", None) == wav_bytes
    assert seen == {"inputs": "Grüezi mitenand.", "parameters": {"voice": "leo"}, "auth": "Bearer hf_test"}


def test_endpoint_needs_its_url(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_test")
    with pytest.raises(ConfigError, match="HF_ORPHEUS_ENDPOINT_URL"):
        endpoint(lambda request: httpx.Response(200)).synthesize("Hoi.", "de", None)


def test_sleeping_endpoint_is_warming_up(orpheus_settings):
    with pytest.raises(WarmingUp):
        endpoint(lambda request: httpx.Response(503)).synthesize("Hoi.", "de", None)


def test_unknown_voice_is_a_config_error(monkeypatch):
    monkeypatch.setenv("ORPHEUS_VOICE", "heidi")
    with pytest.raises(ConfigError, match="ORPHEUS_VOICE"):
        orpheus_tts.voice_from_env()


def test_orpheus_backend_must_be_known(monkeypatch):
    monkeypatch.setenv("ORPHEUS_BACKEND", "hf_provider")
    with pytest.raises(RuntimeError, match="ORPHEUS_BACKEND"):
        orpheus_tts.backend_from_env()


# --- Routing in the API --------------------------------------------------------------------


class Recorder:
    def __init__(self, name, audio):
        self.name, self.audio, self.calls = name, audio, []

    def effective_voice(self, voice):
        return voice

    def model(self, voice):
        return f"{self.name}-model"

    def info(self):
        return {}

    def describe_voice(self):
        return {"mode": "orpheus", "speaker": "tara"}

    def synthesize(self, text, language, voice):
        self.calls.append(language)
        return self.audio


@pytest.fixture
def swiss(monkeypatch, wav_bytes):
    qwen, orpheus = Recorder("qwen", wav_bytes), Recorder("orpheus_endpoint", wav_bytes)
    monkeypatch.setattr(api, "backend", qwen)
    monkeypatch.setattr(api, "swiss_backend", orpheus)
    monkeypatch.setattr(api, "GERMAN", "schweizerdeutsch")
    return qwen, orpheus


def test_schweizerdeutsch_sends_german_to_orpheus_and_the_rest_to_qwen(swiss):
    qwen, orpheus = swiss
    client = TestClient(api.app)
    german = client.post("/speak", data={"text": "Wie hoch ist die Franchise?", "language": "de"})
    french = client.post("/speak", data={"text": "Quelle est la franchise ?", "language": "fr"})
    assert german.status_code == french.status_code == 200
    assert german.headers["X-TTS-Backend"] == "orpheus_endpoint"
    assert german.headers["X-TTS-Model"] == "orpheus_endpoint-model"
    assert orpheus.calls == ["de"] and qwen.calls == ["fr"]


def test_schweizerdeutsch_ignores_a_wrong_qwen_voice_for_german(swiss, monkeypatch):
    monkeypatch.setenv("QWEN_TTS_SPEAKER", "Heidi")
    response = TestClient(api.app).post("/speak", data={"text": "Grüezi.", "language": "de"})
    assert response.status_code == 200


def test_health_shows_the_german_variant(swiss):
    body = TestClient(api.app).get("/health").json()
    assert body["german"] == "schweizerdeutsch"
    assert body["swiss_german"]["backend"] == "orpheus_endpoint"
