"""Each backend against a fake of what it talks to: no network, no model."""

import base64
import importlib.util
import io
import json
import sys
import types
import wave
from pathlib import Path

import httpx
import numpy as np
import pytest

import common
import hf_endpoint_tts
import hf_provider_tts
import hf_space_tts
import local_tts
from common import ConfigError, TTSError, Voice, WarmingUp, instruct_for, model_size_from_env, voice_from_env

# --- Voice and model settings -------------------------------------------------------


def test_default_voice_is_a_ready_made_speaker():
    assert voice_from_env() == Voice(speaker="Aiden")


def test_speaker_is_matched_case_insensitively(monkeypatch):
    monkeypatch.setenv("QWEN_TTS_SPEAKER", "serena")
    assert voice_from_env().speaker == "Serena"


def test_clone_needs_the_transcript(ref_audio, monkeypatch):
    monkeypatch.setenv("QWEN_TTS_REF_TEXT", "")
    with pytest.raises(ConfigError, match="QWEN_TTS_REF_TEXT"):
        voice_from_env()


def test_style_instruction_asks_for_a_native_speaker_in_conversation(monkeypatch):
    instruct = instruct_for("de", "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice")
    assert instruct.startswith("Speak German like a native speaker from Switzerland")
    assert "not like reading a text aloud" in instruct
    assert "French" in instruct_for("fr", "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice")
    # The clone and the 0.6B models take no instruction.
    assert instruct_for("de", "Qwen/Qwen3-TTS-12Hz-1.7B-Base") is None
    assert instruct_for("de", "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice") is None


def test_style_instruction_can_be_replaced_or_switched_off(monkeypatch):
    monkeypatch.setenv("QWEN_TTS_INSTRUCT", "Sprich langsam.")
    assert instruct_for("it", "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice") == "Sprich langsam."
    monkeypatch.setenv("QWEN_TTS_INSTRUCT", "off")
    assert instruct_for("it", "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice") is None


def test_qwen_tts_model_sets_the_size(monkeypatch):
    monkeypatch.setenv("QWEN_TTS_MODEL", "Qwen/Qwen3-TTS-12Hz-0.6B-Base")
    assert model_size_from_env("1.7B") == "0.6B"
    monkeypatch.setenv("QWEN_TTS_MODEL", "Qwen/Qwen2-Audio")
    with pytest.raises(ConfigError):
        model_size_from_env("1.7B")


# --- hf_endpoint ------------------------------------------------------------------------


def endpoint_backend(handler):
    return hf_endpoint_tts.Backend(httpx.Client(transport=httpx.MockTransport(handler)))


@pytest.fixture
def endpoint_settings(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_test")
    monkeypatch.setenv("HF_TTS_ENDPOINT_URL", "https://example.endpoints.huggingface.cloud")


def test_endpoint_sends_text_language_and_speaker(endpoint_settings, wav_bytes):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"audio": base64.b64encode(wav_bytes).decode(), "sampling_rate": 24000})

    audio = endpoint_backend(handler).synthesize("Hallo", "fr", Voice(speaker="Aiden"))

    assert audio == wav_bytes
    assert seen["auth"] == "Bearer hf_test"
    assert seen["body"] == {
        "inputs": "Hallo",
        "parameters": {
            "language": "French",
            "model": "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice",
            "speaker": "Aiden",
            "instruct": instruct_for("fr", "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"),
        },
    }


def test_endpoint_sends_the_reference_for_the_clone(endpoint_settings, ref_audio, wav_bytes):
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content)["parameters"])
        return httpx.Response(200, json=[{"audio": base64.b64encode(wav_bytes).decode()}])

    endpoint_backend(handler).synthesize("Hallo", "de", voice_from_env())

    assert seen["model"] == "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
    assert base64.b64decode(seen["ref_audio"]) == wav_bytes
    assert seen["ref_text"] == "Grüezi, das ist meine Stimme."


@pytest.mark.parametrize(
    ("status", "error", "message"),
    [
        (503, WarmingUp, "starting"),
        (502, WarmingUp, "starting"),
        (401, ConfigError, "HF_TOKEN"),
        (404, ConfigError, "HF_TTS_ENDPOINT_URL"),
        (500, TTSError, "answered 500"),
    ],
)
def test_endpoint_errors(endpoint_settings, status, error, message):
    backend = endpoint_backend(lambda request: httpx.Response(status, text="nope"))
    with pytest.raises(error, match=message):
        backend.synthesize("Hallo", "de", Voice(speaker="Aiden"))


def test_endpoint_not_reachable(endpoint_settings):
    def handler(request):
        raise httpx.ConnectError("no route to host")

    with pytest.raises(TTSError, match="not reachable") as caught:
        endpoint_backend(handler).synthesize("Hallo", "de", Voice(speaker="Aiden"))
    assert caught.value.status_code == 502


def test_endpoint_needs_url_and_token(monkeypatch):
    backend = endpoint_backend(lambda request: pytest.fail("no request without settings"))
    with pytest.raises(ConfigError, match="HF_TTS_ENDPOINT_URL"):
        backend.synthesize("Hallo", "de", Voice(speaker="Aiden"))
    monkeypatch.setenv("HF_TTS_ENDPOINT_URL", "https://example.endpoints.huggingface.cloud")
    with pytest.raises(ConfigError, match="HF_TOKEN"):
        backend.synthesize("Hallo", "de", Voice(speaker="Aiden"))


def test_endpoint_answer_without_audio(endpoint_settings):
    backend = endpoint_backend(lambda request: httpx.Response(200, json={"error": "?"}))
    with pytest.raises(TTSError, match="without audio"):
        backend.synthesize("Hallo", "de", Voice(speaker="Aiden"))


# --- hf_provider --------------------------------------------------------------------------


def provider_backend(handler):
    return hf_provider_tts.Backend(httpx.Client(transport=httpx.MockTransport(handler)))


def test_provider_calls_together_through_the_router(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_test")
    seen = {}
    pcm = (np.array([0, 16384, -16384, 0], dtype="<i2")).tobytes()

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, content=pcm, headers={"content-type": "audio/pcm;rate=24000;channels=1"})

    audio = provider_backend(handler).synthesize("Ciao", "it", Voice(speaker="Ryan"))

    # The router's raw PCM comes back as a WAV with the same samples.
    with wave.open(io.BytesIO(audio)) as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getnframes()) == (24000, 1, 4)
        assert wav.readframes(4) == pcm
    assert seen["url"] == "https://router.huggingface.co/v1/audio/speech"
    assert seen["body"]["model"] == "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice:together"
    assert seen["body"]["voice"] == "ryan"
    assert seen["body"]["language"] == "it"
    assert seen["body"]["response_format"] == "pcm"
    assert seen["body"]["instructions"].startswith("Speak Italian like a native speaker")


def test_provider_has_no_clone(ref_audio):
    backend = hf_provider_tts.Backend()
    voice = backend.effective_voice(voice_from_env())
    assert not voice.clone
    assert backend.model(voice) == "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"


@pytest.mark.parametrize(("status", "message"), [(402, "credit"), (429, "rate limit"), (403, "HF_TOKEN")])
def test_provider_errors(monkeypatch, status, message):
    monkeypatch.setenv("HF_TOKEN", "hf_test")
    with pytest.raises(TTSError, match=message):
        provider_backend(lambda request: httpx.Response(status)).synthesize("Hallo", "de", Voice(speaker="Ryan"))


def test_provider_rejects_other_audio(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_test")
    backend = provider_backend(
        lambda request: httpx.Response(200, content=b"ID3 mp3 data", headers={"content-type": "audio/mpeg"})
    )
    with pytest.raises(TTSError, match="without PCM"):
        backend.synthesize("Hallo", "de", Voice(speaker="Ryan"))


# --- hf_space -----------------------------------------------------------------------------


class FakeSpace:
    def __init__(self, audio_path: Path):
        self.audio_path, self.calls = audio_path, []

    def predict(self, *args, api_name):
        self.calls.append((api_name, args))
        return str(self.audio_path), "Generation completed successfully!"


@pytest.fixture
def space(tmp_path, wav_bytes):
    output = tmp_path / "out.wav"
    output.write_bytes(wav_bytes)
    return FakeSpace(output)


def test_space_reads_italian_with_auto_language(space, wav_bytes):
    audio = hf_space_tts.Backend(space).synthesize("Ciao", "it", Voice(speaker="Aiden"))
    assert audio == wav_bytes
    instruct = instruct_for("it", "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice")
    assert space.calls == [("/generate_custom_voice", ("Ciao", "Auto", "Aiden", instruct, "1.7B"))]


def test_space_does_not_upload_the_real_voice_without_permission(space, ref_audio):
    backend = hf_space_tts.Backend(space)
    voice = backend.effective_voice(voice_from_env())
    backend.synthesize("Hallo", "de", voice)
    assert space.calls[0][0] == "/generate_custom_voice"


def test_space_clones_when_allowed(space, ref_audio, monkeypatch):
    monkeypatch.setenv("HF_SPACE_ALLOW_CLONE", "true")
    pytest.importorskip("gradio_client")
    backend = hf_space_tts.Backend(space)
    backend.synthesize("Hallo", "de", backend.effective_voice(voice_from_env()))
    api_name, args = space.calls[0]
    assert api_name == "/generate_voice_clone"
    assert args[1:] == ("Grüezi, das ist meine Stimme.", "Hallo", "German", False, "1.7B")


def test_space_error_status_without_audio(tmp_path):
    class Failing:
        def predict(self, *args, api_name):
            return None, "Error: RuntimeError: CUDA out of memory"

    with pytest.raises(TTSError, match="CUDA out of memory"):
        hf_space_tts.Backend(Failing()).synthesize("Hallo", "de", Voice(speaker="Aiden"))


# --- local ----------------------------------------------------------------------------------


class FakeQwen:
    """Stands in for qwen_tts.Qwen3TTSModel."""

    def __init__(self):
        self.calls = []

    def create_voice_clone_prompt(self, ref_audio, ref_text):
        self.calls.append(("prompt", ref_audio, ref_text))
        return "prompt-items"

    def generate_voice_clone(self, text, language, voice_clone_prompt):
        self.calls.append(("clone", text, language, voice_clone_prompt))
        return [[0.0] * 2400], 24000

    def generate_custom_voice(self, text, speaker, language, instruct=None):
        self.calls.append(("custom", text, speaker, language, instruct))
        return [[0.0] * 2400], 24000


def local_backend(device: str, model: FakeQwen, voice: Voice):
    backend = local_tts.Backend()
    backend._device = device
    backend._models[backend.model(voice)] = model
    return backend


def test_local_uses_0_6b_without_cuda_and_1_7b_with_it():
    voice = Voice(speaker="Aiden")
    backend = local_tts.Backend()
    backend._device = "mps"
    assert backend.model(voice) == "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"
    backend._device = "cuda:0"
    assert backend.model(voice) == "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"


def test_local_clone_analyses_the_reference_once(ref_audio):
    model, voice = FakeQwen(), voice_from_env()
    backend = local_backend("cpu", model, voice)

    first = backend.synthesize("Uno", "it", voice)
    backend.synthesize("Due", "it", voice)

    assert first.startswith(b"RIFF")
    assert [call[0] for call in model.calls] == ["prompt", "clone", "clone"]
    assert model.calls[1] == ("clone", "Uno", "Italian", "prompt-items")


def test_local_speaker_without_instruction_on_0_6b(monkeypatch):
    model, voice = FakeQwen(), Voice(speaker="Uncle_Fu")
    local_backend("cpu", model, voice).synthesize("Hello", "en", voice)
    assert model.calls == [("custom", "Hello", "uncle_fu", "English", None)]


def test_local_speaker_with_instruction_on_1_7b(monkeypatch):
    model, voice = FakeQwen(), Voice(speaker="Serena")
    local_backend("cuda:0", model, voice).synthesize("Hallo", "de", voice)
    assert model.calls[0][4].startswith("Speak German like a native speaker")


def test_local_picks_cuda_then_mps_then_cpu(monkeypatch):
    def fake_torch(cuda, mps):
        return types.SimpleNamespace(
            cuda=types.SimpleNamespace(is_available=lambda: cuda),
            backends=types.SimpleNamespace(mps=types.SimpleNamespace(is_available=lambda: mps)),
        )

    for cuda, mps, expected in [(True, True, "cuda:0"), (False, True, "mps"), (False, False, "cpu")]:
        monkeypatch.setattr(local_tts, "_torch", lambda: fake_torch(cuda, mps))
        assert local_tts.pick_device() == expected


# --- The endpoint's custom handler ----------------------------------------------------------


@pytest.fixture
def handler_module(monkeypatch):
    """hf_endpoint/handler.py with torch and qwen_tts replaced by fakes."""
    loaded = []

    class FakeModelClass:
        @staticmethod
        def from_pretrained(name, **kwargs):
            loaded.append(name)
            return FakeQwen()

    monkeypatch.setitem(sys.modules, "qwen_tts", types.SimpleNamespace(Qwen3TTSModel=FakeModelClass))
    monkeypatch.setitem(
        sys.modules,
        "torch",
        types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: False), float32="f32", bfloat16="bf16"),
    )
    path = Path(__file__).resolve().parents[1] / "hf_endpoint" / "handler.py"
    spec = importlib.util.spec_from_file_location("endpoint_handler", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.loaded = loaded
    return module


def test_handler_preloads_and_clones(handler_module, monkeypatch, wav_bytes):
    monkeypatch.delenv("QWEN_TTS_PRELOAD", raising=False)
    handler = handler_module.EndpointHandler()
    assert handler_module.loaded == ["Qwen/Qwen3-TTS-12Hz-1.7B-Base"]

    reference = base64.b64encode(wav_bytes).decode()
    request = {"inputs": "Hallo", "parameters": {"language": "German", "ref_audio": reference, "ref_text": "Grüezi"}}
    first = handler(request)
    handler(request)

    assert base64.b64decode(first["audio"]).startswith(b"RIFF")
    assert first["sampling_rate"] == 24000 and first["seconds"] == 0.1
    model = handler.models["Qwen/Qwen3-TTS-12Hz-1.7B-Base"]
    prompts = [call for call in model.calls if call[0] == "prompt"]
    assert len(prompts) == 1  # the reference is analysed once
    # qwen-tts reads plain base64 containing "/" as a file path; the prefix avoids that.
    assert prompts[0][1].startswith("data:audio/wav;base64,")


def test_handler_custom_voice_and_bad_requests(handler_module, monkeypatch):
    monkeypatch.setenv("QWEN_TTS_PRELOAD", "")
    handler = handler_module.EndpointHandler()
    result = handler(
        {
            "inputs": "Bonjour",
            "parameters": {
                "model": "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice",
                "speaker": "Serena",
                "language": "French",
                "instruct": "Sans accent.",
            },
        }
    )
    assert result["sampling_rate"] == 24000
    model = handler.models["Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"]
    assert model.calls == [("custom", "Bonjour", "serena", "French", "Sans accent.")]
    with pytest.raises(ValueError, match="model must be"):
        handler({"inputs": "x", "parameters": {"model": "someone/else"}})
    with pytest.raises(ValueError, match="ref_audio"):
        handler({"inputs": "x", "parameters": {"model": "Qwen/Qwen3-TTS-12Hz-0.6B-Base"}})
    with pytest.raises(ValueError, match="inputs"):
        handler({"parameters": {}})


def test_qwen_uses_its_own_token_when_set(monkeypatch):
    """HF_TTS_TOKEN is for the Qwen voice; the Swiss German voice keeps HF_TOKEN."""
    monkeypatch.setenv("HF_TOKEN", "hf_swiss")
    monkeypatch.setenv("HF_TTS_TOKEN", "hf_qwen")
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(403)

    with pytest.raises(TTSError, match="HF_TTS_TOKEN is not accepted"):
        provider_backend(handler).synthesize("Bonjour", "fr", Voice(speaker="Ryan"))
    assert seen["auth"] == "Bearer hf_qwen"
    assert common.hf_token() == "hf_swiss"


def test_qwen_falls_back_to_hf_token(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "hf_both")
    assert common.tts_token() == "hf_both"
