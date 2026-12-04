"""Custom handler for a Hugging Face Inference Endpoint running Qwen3-TTS.

Upload this file and requirements.txt to a model repository of your own and
create the endpoint from it (src/tts/README.md, "Inference Endpoint"). The
weights are not in that repository: the handler loads them from the Qwen
model pages on the Hub when the endpoint starts.

Request (JSON):
    {"inputs": "Text to read",
     "parameters": {"language": "German",
                    "model": "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
                    "ref_audio": "<base64 WAV>", "ref_text": "...",   # voice clone (Base model)
                    "speaker": "Aiden", "instruct": "..."}}            # ready-made voice (CustomVoice model)
Response (JSON):
    {"audio": "<base64 16-bit WAV>", "sampling_rate": 24000, "seconds": 3.2}

Endpoint environment variable (optional):
    QWEN_TTS_PRELOAD  comma-separated models loaded at startup, so the first
                      request after a cold start does not wait for them
                      (default: Qwen/Qwen3-TTS-12Hz-1.7B-Base)
"""

from __future__ import annotations

import base64
import hashlib
import io
import os
import threading
import wave

import numpy as np
import torch
from qwen_tts import Qwen3TTSModel

ALLOWED_MODELS = {
    f"Qwen/Qwen3-TTS-12Hz-{size}-{variant}"
    for size in ("0.6B", "1.7B")
    for variant in ("Base", "CustomVoice")
}
DEFAULT_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
LANGUAGES = {"German", "French", "Italian", "English", "Auto"}
MAX_TEXT_CHARS = 4000
MAX_PROMPTS = 8  # cached reference voices


def _encode_wav(samples, sampling_rate: int) -> bytes:
    pcm = (np.clip(np.asarray(samples, dtype=np.float32).reshape(-1), -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(int(sampling_rate))
        wav.writeframes(pcm.tobytes())
    return buffer.getvalue()


class EndpointHandler:
    def __init__(self, path: str = ""):
        # `path` is the cloned repository (only this handler); the weights come from the Hub.
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        self.models: dict[str, Qwen3TTSModel] = {}
        self.prompts: dict[str, object] = {}
        self.lock = threading.Lock()
        preload = os.environ.get("QWEN_TTS_PRELOAD", DEFAULT_MODEL)
        for name in filter(None, (part.strip() for part in preload.split(","))):
            self._model(name)

    def _model(self, name: str) -> Qwen3TTSModel:
        if name not in ALLOWED_MODELS:
            raise ValueError(f"model must be one of {sorted(ALLOWED_MODELS)}, not {name!r}")
        if name not in self.models:
            cuda = self.device.startswith("cuda")
            self.models[name] = Qwen3TTSModel.from_pretrained(
                name,
                device_map=self.device,
                dtype=torch.bfloat16 if cuda else torch.float32,
                attn_implementation="sdpa",  # flash-attn needs a compiler in the image; sdpa is built in
            )
        return self.models[name]

    def _clone_prompt(self, tts: Qwen3TTSModel, name: str, ref_audio: str, ref_text: str):
        # The same reference comes with every request: analyse it once.
        key = hashlib.sha256(f"{name}\n{ref_text}\n{ref_audio}".encode()).hexdigest()
        if key not in self.prompts:
            if len(self.prompts) >= MAX_PROMPTS:
                self.prompts.pop(next(iter(self.prompts)))
            self.prompts[key] = tts.create_voice_clone_prompt(ref_audio=ref_audio, ref_text=ref_text)
        return self.prompts[key]

    def __call__(self, data: dict) -> dict:
        text = data.get("inputs")
        parameters = data.get("parameters") or {}
        if not isinstance(text, str) or not text.strip():
            raise ValueError("inputs must be the text to read")
        if len(text) > MAX_TEXT_CHARS:
            raise ValueError(f"inputs is longer than {MAX_TEXT_CHARS} characters")
        language = parameters.get("language", "Auto")
        if language not in LANGUAGES:
            raise ValueError(f"language must be one of {sorted(LANGUAGES)}")
        name = parameters.get("model", DEFAULT_MODEL)
        ref_audio, ref_text = parameters.get("ref_audio"), parameters.get("ref_text")

        with self.lock:  # one generation at a time on the GPU
            tts = self._model(name)
            if name.endswith("-Base"):
                if not ref_audio or not ref_text:
                    raise ValueError("the Base model clones a voice: send ref_audio (base64 WAV) and ref_text")
                if ref_audio.startswith("data:"):
                    ref_audio = ref_audio.split(",", 1)[-1]
                base64.b64decode(ref_audio, validate=True)  # fails early on garbage
                # qwen-tts takes a base64 string for audio only with this prefix: plain
                # base64 contains "/" and would be read as a file path.
                ref_audio = "data:audio/wav;base64," + ref_audio
                wavs, sampling_rate = tts.generate_voice_clone(
                    text=text,
                    language=language,
                    voice_clone_prompt=self._clone_prompt(tts, name, ref_audio, ref_text),
                )
            else:
                wavs, sampling_rate = tts.generate_custom_voice(
                    text=text,
                    speaker=str(parameters.get("speaker", "Aiden")).lower(),
                    language=language,
                    instruct=parameters.get("instruct") or None,  # style; only 1.7B uses it
                )
        samples = np.asarray(wavs[0])
        return {
            "audio": base64.b64encode(_encode_wav(samples, sampling_rate)).decode("ascii"),
            "sampling_rate": int(sampling_rate),
            "seconds": round(len(samples) / sampling_rate, 2),
        }
