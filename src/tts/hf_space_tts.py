"""Qwen3-TTS through the official public Space Qwen/Qwen3-TTS (TTS_BACKEND=hf_space).

Free, but for trying it out only: the Space runs on ZeroGPU, each request
takes up to 60 s of GPU time from the daily ZeroGPU quota of the account behind
HF_TOKEN (or of the anonymous caller without one), and nobody guarantees the
Space stays up or keeps its API.

Voice clone: sending the reference audio uploads a real person's voice to a
public third-party Space. So the clone is used only with
HF_SPACE_ALLOW_CLONE=true; otherwise the Space reads with QWEN_TTS_SPEAKER.

Needs the "space" extra: uv sync --extra space
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

from common import LANGUAGE_NAMES, ConfigError, TTSError, Voice, WarmingUp, instruct_for, model_id, model_size_from_env

SPACE = "Qwen/Qwen3-TTS"
# The Space's language list lacks Italian (the model has it): "Auto" lets the model detect it.
SPACE_LANGUAGES = {"German", "French", "English"}


def clone_allowed() -> bool:
    return os.environ.get("HF_SPACE_ALLOW_CLONE", "").strip().lower() in ("1", "true", "yes")


class Backend:
    name = "hf_space"

    def __init__(self, client=None):
        self._client = client
        self._lock = threading.Lock()

    def _connect(self):
        with self._lock:
            if self._client is None:
                try:
                    from gradio_client import Client
                except ImportError as error:
                    raise ConfigError("gradio_client is missing: run uv sync --extra space") from error
                token = (os.environ.get("HF_TTS_TOKEN", "") or os.environ.get("HF_TOKEN", "")).strip() or None
                try:
                    self._client = Client(SPACE, token=token, verbose=False, analytics_enabled=False)
                except Exception as error:  # Space asleep, building or gone
                    raise WarmingUp(f"the Space {SPACE} is not ready: {error}") from error
            return self._client

    def effective_voice(self, voice: Voice) -> Voice:
        return voice if voice.clone and clone_allowed() else Voice(speaker=voice.speaker)

    def model(self, voice: Voice) -> str:
        return model_id(voice, model_size_from_env("1.7B"))

    def info(self) -> dict:
        return {"space": SPACE, "voice_clone_allowed": clone_allowed()}

    def synthesize(self, text: str, language: str, voice: Voice) -> bytes:
        client = self._connect()
        size = model_size_from_env("1.7B")
        name = LANGUAGE_NAMES[language]
        space_language = name if name in SPACE_LANGUAGES else "Auto"
        try:
            if voice.clone:
                from gradio_client import handle_file

                result = client.predict(
                    handle_file(str(voice.ref_audio)),
                    voice.ref_text,
                    text,
                    space_language,
                    False,  # use_xvector_only: no, the transcript gives the better clone
                    size,
                    api_name="/generate_voice_clone",
                )
            else:
                result = client.predict(
                    text,
                    space_language,
                    voice.speaker,
                    instruct_for(language, self.model(voice)) or "",
                    size,
                    api_name="/generate_custom_voice",
                )
        except Exception as error:
            message = str(error)
            if "quota" in message.lower():
                raise TTSError(f"ZeroGPU quota of the Space used up: {message[:200]}") from error
            raise TTSError(f"the Space {SPACE} failed: {message[:300]}") from error
        return _audio(result)


def _audio(result) -> bytes:
    audio_path, status = result if isinstance(result, (list, tuple)) else (result, "")
    if not audio_path:
        raise TTSError(f"the Space returned no audio: {status}")
    data = Path(audio_path).read_bytes()
    if not data.startswith(b"RIFF"):
        raise TTSError("the Space returned audio that is not WAV")
    return data
