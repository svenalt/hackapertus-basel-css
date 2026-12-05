"""Swiss German voice: Orpheus with the adapter griffing52/orpheus-swiss-german-lora.

Used for German answers when TTS_GERMAN=schweizerdeutsch; French, Italian and
English stay with TTS_BACKEND (Qwen3-TTS), because the adapter speaks only
(Swiss) German. ORPHEUS_BACKEND picks where it runs:

    hf_endpoint (default)  your own Inference Endpoint with orpheus_endpoint/handler.py;
                           needs HF_ORPHEUS_ENDPOINT_URL and HF_TOKEN
    mlx                    the GPU of an Apple-silicon Mac, streamed, about real time
                           (orpheus_mlx_tts.py); prepare it once with orpheus_mlx_convert.py
    local                  this machine with PyTorch (slow: about 5 s per second of speech
                           on a Mac), needs the "orpheus" extra: uv sync --extra orpheus

No Inference Provider offers the model, hence no serverless option.
ORPHEUS_VOICE picks the Orpheus speaker (default tara).
"""

from __future__ import annotations

import importlib.util
import os
import threading
from pathlib import Path

import httpx

from common import ConfigError, TTSError, Voice, encode_wav, hf_token
from hf_endpoint_tts import TIMEOUT, _audio

MODEL = "griffing52/orpheus-swiss-german-lora"
VOICES = ("tara", "leah", "jess", "leo", "dan", "mia", "zac", "zoe")
DEFAULT_VOICE = "tara"
BACKEND_NAMES = ("hf_endpoint", "mlx", "local")
SAMPLING_RATE = 24000


def voice_from_env() -> str:
    configured = os.environ.get("ORPHEUS_VOICE", "").strip().lower()
    if not configured:
        return DEFAULT_VOICE
    if configured not in VOICES:
        raise ConfigError(f"ORPHEUS_VOICE must be one of {', '.join(VOICES)}, not {configured!r}")
    return configured


class EndpointBackend:
    name = "orpheus_endpoint"

    def __init__(self, client: httpx.Client | None = None):
        self._client = client or httpx.Client(timeout=TIMEOUT)

    def _url(self) -> str:
        url = os.environ.get("HF_ORPHEUS_ENDPOINT_URL", "").strip()
        if not url:
            raise ConfigError(
                "HF_ORPHEUS_ENDPOINT_URL is not set (the URL of your Orpheus Inference Endpoint, see src/tts/README.md)"
            )
        return url

    def effective_voice(self, voice: Voice) -> Voice:
        return voice

    def model(self, voice: Voice) -> str:
        return MODEL

    def info(self) -> dict:
        return {"endpoint_configured": bool(os.environ.get("HF_ORPHEUS_ENDPOINT_URL", "").strip())}

    def describe_voice(self) -> dict:
        return {"mode": "orpheus", "speaker": voice_from_env()}

    def synthesize(self, text: str, language: str, voice: Voice) -> bytes:
        url, token, speaker = self._url(), hf_token(), voice_from_env()
        try:
            response = self._client.post(
                url,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                json={"inputs": text, "parameters": {"voice": speaker}},
            )
        except httpx.TimeoutException as error:
            raise TTSError("the Orpheus endpoint did not answer in time") from error
        except httpx.HTTPError as error:
            raise TTSError(f"the Orpheus endpoint is not reachable: {error}") from error
        return _audio(response, "HF_ORPHEUS_ENDPOINT_URL")


def _handler_module():
    """orpheus_endpoint/handler.py, the same generation code as on the endpoint."""
    path = Path(__file__).resolve().parent / "orpheus_endpoint" / "handler.py"
    spec = importlib.util.spec_from_file_location("orpheus_handler", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LocalBackend:
    name = "orpheus_local"

    def __init__(self):
        self._speaker = None
        self._lock = threading.Lock()

    def effective_voice(self, voice: Voice) -> Voice:
        return voice

    def model(self, voice: Voice) -> str:
        return MODEL

    def info(self) -> dict:
        return {"loaded": self._speaker is not None}

    def describe_voice(self) -> dict:
        return {"mode": "orpheus", "speaker": voice_from_env()}

    def synthesize(self, text: str, language: str, voice: Voice) -> bytes:
        speaker = voice_from_env()
        with self._lock:
            if self._speaker is None:
                handler = _handler_module()
                try:
                    self._speaker = handler.OrpheusSpeaker(token=os.environ.get("HF_TOKEN", "").strip() or None)
                except ImportError as error:
                    raise ConfigError(
                        f"{error.name or 'a package'} is missing: run uv sync --extra orpheus"
                    ) from error
                except OSError as error:  # gated base model, no network, wrong name
                    # transformers reports a refused gated download as "couldn't connect".
                    raise ConfigError(
                        "the Orpheus model cannot be loaded; the base model is gated: accept its terms on "
                        "huggingface.co/canopylabs/3b-de-ft-research_release and give HF_TOKEN \"read access "
                        f"to public gated repos\" ({error})"
                    ) from error
                self._sampling_rate = handler.SAMPLING_RATE
        try:
            samples = self._speaker.speak(text, speaker)
        except RuntimeError as error:
            raise TTSError(f"Orpheus failed: {error}") from error
        if not len(samples):
            raise TTSError("Orpheus produced no audio for this text")
        return encode_wav(samples, self._sampling_rate)


def backend_from_env():
    name = os.environ.get("ORPHEUS_BACKEND", "").strip() or "hf_endpoint"
    if name not in BACKEND_NAMES:
        raise RuntimeError(f"ORPHEUS_BACKEND must be one of {', '.join(BACKEND_NAMES)}, not {name!r}")
    if name == "mlx":
        import orpheus_mlx_tts

        return orpheus_mlx_tts.Backend()
    return EndpointBackend() if name == "hf_endpoint" else LocalBackend()
