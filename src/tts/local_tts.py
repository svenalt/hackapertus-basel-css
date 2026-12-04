"""Qwen3-TTS in this process (TTS_BACKEND=local).

For testing on a laptop with 0.6B, and on a GPU server with 1.7B: the same
weights as the endpoint, nothing leaves the machine. The device is chosen
automatically: CUDA, else Apple MPS, else CPU. Without CUDA the default size
is 0.6B (QWEN_TTS_MODEL overrides it).

Needs the "local" extra (torch and qwen-tts): uv sync --extra local
The weights (about 2.5 GB for 0.6B, 4 GB for 1.7B) are downloaded on first use
into the Hugging Face cache (HF_HOME).
"""

from __future__ import annotations

import threading

from common import LANGUAGE_NAMES, ConfigError, TTSError, Voice, encode_wav, instruct_for, model_id, model_size_from_env


def _torch():
    try:
        import torch
    except ImportError as error:
        raise ConfigError("torch is missing: run uv sync --extra local") from error
    return torch


def pick_device() -> str:
    torch = _torch()
    if torch.cuda.is_available():
        return "cuda:0"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class Backend:
    name = "local"

    def __init__(self):
        self._models: dict[str, object] = {}
        self._prompts: dict[tuple, object] = {}
        # One generation at a time: the model is not thread-safe and the GPU is busy anyway.
        self._lock = threading.Lock()
        self._device: str | None = None

    def device(self) -> str:
        if self._device is None:
            self._device = pick_device()
        return self._device

    def effective_voice(self, voice: Voice) -> Voice:
        return voice

    def model(self, voice: Voice) -> str:
        default = "1.7B" if self.device().startswith("cuda") else "0.6B"
        return model_id(voice, model_size_from_env(default))

    def info(self) -> dict:
        try:
            return {"device": self.device(), "loaded": sorted(self._models)}
        except ConfigError as error:
            return {"device": None, "problem": str(error)}

    def _load(self, name: str):
        if name not in self._models:
            torch = _torch()
            try:
                from qwen_tts import Qwen3TTSModel
            except ImportError as error:
                raise ConfigError("qwen-tts is missing: run uv sync --extra local") from error
            device = self.device()
            cuda = device.startswith("cuda")
            attention = "sdpa"
            if cuda:
                try:
                    import flash_attn  # noqa: F401

                    attention = "flash_attention_2"
                except ImportError:
                    pass
            self._models[name] = Qwen3TTSModel.from_pretrained(
                name,
                device_map=device,
                # bfloat16 on CUDA as recommended; float32 on MPS and CPU, where half precision is unreliable.
                dtype=torch.bfloat16 if cuda else torch.float32,
                attn_implementation=attention,
            )
        return self._models[name]

    def _clone_prompt(self, tts, name: str, voice: Voice):
        # The reference is analysed once per file version, not for every answer.
        key = (name, str(voice.ref_audio), voice.ref_audio.stat().st_mtime, voice.ref_text)
        if key not in self._prompts:
            self._prompts[key] = tts.create_voice_clone_prompt(
                ref_audio=str(voice.ref_audio), ref_text=voice.ref_text
            )
        return self._prompts[key]

    def synthesize(self, text: str, language: str, voice: Voice) -> bytes:
        name = self.model(voice)
        with self._lock:
            tts = self._load(name)
            try:
                if voice.clone:
                    wavs, sampling_rate = tts.generate_voice_clone(
                        text=text,
                        language=LANGUAGE_NAMES[language],
                        voice_clone_prompt=self._clone_prompt(tts, name, voice),
                    )
                else:
                    wavs, sampling_rate = tts.generate_custom_voice(
                        text=text,
                        speaker=voice.speaker.lower(),
                        language=LANGUAGE_NAMES[language],
                        instruct=instruct_for(language, name),
                    )
            except Exception as error:
                raise TTSError(f"Qwen3-TTS failed: {error}") from error
        return encode_wav(wavs[0], sampling_rate)
