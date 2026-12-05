"""Tests never call Hugging Face or download a model: every backend gets a fake.

The environment is set before api.py is imported, so a developer's .env (which
load_dotenv does not let override variables that are already set) cannot
switch the tests to a real backend.
"""

import os

TTS_VARIABLES = (
    "TTS_BACKEND",
    "HF_TOKEN",
    "HF_TTS_TOKEN",
    "HF_TTS_ENDPOINT_URL",
    "HF_SPACE_ALLOW_CLONE",
    "QWEN_TTS_MODEL",
    "QWEN_TTS_SPEAKER",
    "QWEN_TTS_REF_AUDIO",
    "QWEN_TTS_REF_TEXT",
    "QWEN_TTS_INSTRUCT",
    "TTS_SPEED",
    "TTS_GERMAN",
    "ORPHEUS_BACKEND",
    "ORPHEUS_VOICE",
    "HF_ORPHEUS_ENDPOINT_URL",
    "ORPHEUS_MLX_BITS",
    "ORPHEUS_MLX_MODEL",
)
for name in TTS_VARIABLES:
    os.environ[name] = ""
os.environ["TTS_BACKEND"] = "hf_endpoint"

import pytest  # noqa: E402

from common import encode_wav  # noqa: E402


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in TTS_VARIABLES[1:]:
        monkeypatch.setenv(name, "")


@pytest.fixture
def wav_bytes() -> bytes:
    """Half a second of silence at 24 kHz, as Qwen3-TTS outputs it."""
    return encode_wav([0.0] * 12000, 24000)


@pytest.fixture
def ref_audio(tmp_path, wav_bytes, monkeypatch):
    """A reference voice for the clone, outside the repo like the real one."""
    path = tmp_path / "stimme.ref.wav"
    path.write_bytes(wav_bytes)
    monkeypatch.setenv("QWEN_TTS_REF_AUDIO", str(path))
    monkeypatch.setenv("QWEN_TTS_REF_TEXT", "Grüezi, das ist meine Stimme.")
    return path
