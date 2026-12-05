"""Qwen3-TTS on your own Hugging Face Inference Endpoint (TTS_BACKEND=hf_endpoint).

The endpoint runs the custom handler in hf_endpoint/handler.py on a GPU;
README.md describes how to create it. It needs HF_TTS_ENDPOINT_URL and HF_TTS_TOKEN (else HF_TOKEN).
Only the answer text (and, for the clone, the reference audio) is sent.

With "Scale to zero" the endpoint sleeps after a while without requests. The
first request then wakes it, which takes a few minutes; until it is ready the
endpoint answers 503, which becomes WarmingUp here (HTTP 503 with Retry-After).
"""

from __future__ import annotations

import base64
import binascii
import os

import httpx

from common import (
    LANGUAGE_NAMES,
    ConfigError,
    TTSError,
    Voice,
    WarmingUp,
    instruct_for,
    model_id,
    model_size_from_env,
    tts_token,
    tts_token_name,
)

# Long answers take a while on a cold GPU; a sleeping endpoint answers at once with 503.
TIMEOUT = httpx.Timeout(180.0, connect=10.0)


class Backend:
    name = "hf_endpoint"

    def __init__(self, client: httpx.Client | None = None):
        self._client = client or httpx.Client(timeout=TIMEOUT)

    def _url(self) -> str:
        url = os.environ.get("HF_TTS_ENDPOINT_URL", "").strip()
        if not url:
            raise ConfigError("HF_TTS_ENDPOINT_URL is not set (the URL of your Inference Endpoint, see src/tts/README.md)")
        return url

    def effective_voice(self, voice: Voice) -> Voice:
        return voice

    def model(self, voice: Voice) -> str:
        return model_id(voice, model_size_from_env("1.7B"))

    def info(self) -> dict:
        return {"endpoint_configured": bool(os.environ.get("HF_TTS_ENDPOINT_URL", "").strip())}

    def synthesize(self, text: str, language: str, voice: Voice) -> bytes:
        url, token = self._url(), tts_token()
        parameters = {"language": LANGUAGE_NAMES[language], "model": self.model(voice)}
        if voice.clone:
            parameters["ref_audio"] = base64.b64encode(voice.ref_audio_bytes()).decode("ascii")
            parameters["ref_text"] = voice.ref_text
        else:
            parameters["speaker"] = voice.speaker
            instruct = instruct_for(language, parameters["model"])
            if instruct:
                parameters["instruct"] = instruct
        try:
            response = self._client.post(
                url,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                json={"inputs": text, "parameters": parameters},
            )
        except httpx.TimeoutException as error:
            raise TTSError("the Inference Endpoint did not answer in time") from error
        except httpx.HTTPError as error:
            raise TTSError(f"the Inference Endpoint is not reachable: {error}") from error
        return _audio(response, token_variable=tts_token_name())


def _audio(
    response: httpx.Response, url_variable: str = "HF_TTS_ENDPOINT_URL", token_variable: str = "HF_TOKEN"
) -> bytes:
    status = response.status_code
    if status in (502, 503):
        # Scaled to zero or still initializing: the request has woken it up.
        raise WarmingUp(
            "the Inference Endpoint is starting (scale to zero); it takes a few minutes, try again then"
        )
    if status in (401, 403):
        raise ConfigError(f"{token_variable} is not accepted by the Inference Endpoint (wrong token or no access)")
    if status == 404:
        raise ConfigError(f"{url_variable} is wrong: the endpoint does not exist")
    if status >= 400:
        raise TTSError(f"the Inference Endpoint answered {status}: {response.text[:300]}")
    try:
        body = response.json()
        if isinstance(body, list):  # the inference toolkit may wrap the result in a list
            body = body[0]
        return base64.b64decode(body["audio"], validate=True)
    except (ValueError, KeyError, IndexError, TypeError, binascii.Error) as error:
        raise TTSError("the Inference Endpoint answered without audio") from error
