"""Qwen3-TTS through Hugging Face Inference Providers (TTS_BACKEND=hf_provider).

Serverless, no endpoint to create: only Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice is
served, by Together, so there is no voice clone here; it reads with
QWEN_TTS_SPEAKER even when a reference audio is configured. Needs HF_TTS_TOKEN
(else HF_TOKEN) with the permission ("Make calls to Inference Providers"); Together bills per character through
your Hugging Face account. Together is a US provider: for testing, not for the
sovereign deployment.

huggingface_hub has no text-to-speech helper for Together, so the request goes
to the router's OpenAI-style route POST /v1/audio/speech, with ":together"
after the model id. The router forwards it (through OpenRouter, per its
response headers) and answers raw PCM; WAV is not offered. The old route
/together/v1/audio/speech is refused ("no longer supported"). Checked on 2026-12-04.
"""

from __future__ import annotations

import re

import httpx

from common import ConfigError, TTSError, Voice, instruct_for, tts_token, tts_token_name, model_size_from_env, pcm16_to_wav

HF_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
PROVIDER = "together"
ROUTER_URL = "https://router.huggingface.co/v1/audio/speech"
SAMPLING_RATE = 24000  # what the router answers with (Content-Type: audio/pcm;rate=24000)
TIMEOUT = httpx.Timeout(120.0, connect=10.0)


class Backend:
    name = "hf_provider"

    def __init__(self, client: httpx.Client | None = None):
        self._client = client or httpx.Client(timeout=TIMEOUT)

    def effective_voice(self, voice: Voice) -> Voice:
        return Voice(speaker=voice.speaker)  # no clone through the provider

    def model(self, voice: Voice) -> str:
        if model_size_from_env("1.7B") != "1.7B":
            raise ConfigError("hf_provider serves only the 1.7B CustomVoice model; unset QWEN_TTS_MODEL")
        return HF_MODEL

    def info(self) -> dict:
        return {"provider": PROVIDER, "voice_clone": False}

    def synthesize(self, text: str, language: str, voice: Voice) -> bytes:
        self.model(voice)
        token = tts_token()
        body = {
            "model": f"{HF_MODEL}:{PROVIDER}",
            "input": text,
            "voice": voice.speaker.lower(),
            "language": language,  # ISO codes: de, fr, it, en
            "response_format": "pcm",  # 16-bit little-endian mono; the router offers no WAV
        }
        instruct = instruct_for(language, HF_MODEL)
        if instruct:
            body["instructions"] = instruct  # Qwen's style instruction, OpenAI's field name
        try:
            response = self._client.post(ROUTER_URL, headers={"Authorization": f"Bearer {token}"}, json=body)
        except httpx.TimeoutException as error:
            raise TTSError(f"{PROVIDER} did not answer in time") from error
        except httpx.HTTPError as error:
            raise TTSError(f"the Hugging Face router is not reachable: {error}") from error
        status = response.status_code
        if status in (401, 403):
            raise ConfigError(
                f"{tts_token_name()} is not accepted (it needs the permission \"Make calls to Inference Providers\")"
            )
        if status == 402:
            raise TTSError("the Inference Providers credit of the Hugging Face account is used up")
        if status == 429:
            raise TTSError(f"{PROVIDER} rate limit reached, try again in a moment")
        if status >= 400:
            raise TTSError(f"{PROVIDER} answered {status}: {response.text[:300]}")
        return _wav_from_pcm(response)


def _wav_from_pcm(response: httpx.Response) -> bytes:
    content_type = response.headers.get("content-type", "")
    if not content_type.startswith("audio/pcm") or len(response.content) < 2:
        raise TTSError(f"{PROVIDER} answered without PCM audio ({content_type or 'no content type'})")
    rate = re.search(r"rate=(\d+)", content_type)
    return pcm16_to_wav(response.content, int(rate.group(1)) if rate else SAMPLING_RATE)
