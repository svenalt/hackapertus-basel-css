"""What every TTS backend shares: errors, the voice, the model choice and WAV encoding.

Voice: with QWEN_TTS_REF_AUDIO (a WAV of a real person, outside the repo) and
QWEN_TTS_REF_TEXT (what is said in it) the Base model clones that voice.
Without them the CustomVoice model reads with a ready-made speaker
(QWEN_TTS_SPEAKER).

Style: the 1.7B CustomVoice model takes a spoken-style instruction. By
default it asks for a native speaker of the target language in a warm phone
conversation (the nine speakers are Chinese, English, Japanese and Korean
natives, and read text sounds synthetic); QWEN_TTS_INSTRUCT replaces it, "off" sends none. The Base
model (clone) and the 0.6B models take no instruction.

Model: QWEN_TTS_MODEL picks the size (0.6B or 1.7B) by naming either variant,
e.g. Qwen/Qwen3-TTS-12Hz-0.6B-Base. The variant always follows the voice:
Base for the clone, CustomVoice for a speaker.
"""

from __future__ import annotations

import io
import os
import re
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# The voicebot's languages, as Qwen3-TTS names them.
LANGUAGE_NAMES = {"de": "German", "fr": "French", "it": "Italian", "en": "English"}

# The nine speakers of the CustomVoice models (Qwen3-TTS README). None is a
# native German, French or Italian speaker; the two English ones carry the
# least accent into those languages.
SPEAKERS = ("Vivian", "Serena", "Uncle_Fu", "Dylan", "Eric", "Ryan", "Aiden", "Ono_Anna", "Sohee")
DEFAULT_SPEAKER = "Aiden"

# Written in English, the language of Qwen's own instruction examples. Chosen
# by ear on 2026-12-04 from five variants: asking for a phone conversation
# sounded more human than "calm and professional", which sounded read aloud.
DEFAULT_INSTRUCT = (
    "Speak {language} like a native speaker from Switzerland talking to a customer on the phone: "
    "natural, warm and conversational, with lively intonation, small natural pauses and a "
    "friendly smile in the voice; relaxed, natural pace, not like reading a text aloud."
)
MAX_INSTRUCT_CHARS = 500

SIZES = ("0.6B", "1.7B")
_MODEL_ID = re.compile(r"Qwen/Qwen3-TTS-12Hz-(0\.6B|1\.7B)-(Base|CustomVoice)")
MAX_REF_AUDIO_BYTES = 10 * 1024 * 1024


class TTSError(Exception):
    """The backend failed (outage, quota, bad answer): HTTP 502."""

    status_code = 502


class ConfigError(TTSError):
    """Missing or wrong setting (token, endpoint URL, reference audio): HTTP 503."""

    status_code = 503


class WarmingUp(TTSError):
    """The backend is starting (endpoint scaled to zero, Space waking up): HTTP 503, retry later."""

    status_code = 503
    retry_after_seconds = 60


@dataclass(frozen=True)
class Voice:
    speaker: str
    ref_audio: Path | None = None
    ref_text: str | None = None

    @property
    def clone(self) -> bool:
        return self.ref_audio is not None

    def describe(self) -> dict:
        # The file name only: the path is machine-specific and the voice is a real person's.
        if self.clone:
            return {"mode": "clone", "ref_audio": self.ref_audio.name}
        return {"mode": "speaker", "speaker": self.speaker}

    def ref_audio_bytes(self) -> bytes:
        try:
            return self.ref_audio.read_bytes()
        except OSError as error:
            raise ConfigError(f"QWEN_TTS_REF_AUDIO cannot be read: {error}") from error


def speaker_from_env() -> str:
    configured = os.environ.get("QWEN_TTS_SPEAKER", "").strip()
    if not configured:
        return DEFAULT_SPEAKER
    for speaker in SPEAKERS:
        if speaker.lower() == configured.lower():
            return speaker
    raise ConfigError(f"QWEN_TTS_SPEAKER must be one of {', '.join(SPEAKERS)}, not {configured!r}")


def instruct_for(language: str, model: str) -> str | None:
    """The style instruction for this language, None where the model takes none."""
    if not model.endswith("1.7B-CustomVoice"):
        return None
    configured = os.environ.get("QWEN_TTS_INSTRUCT", "").strip()
    if configured.lower() == "off":
        return None
    instruct = configured or DEFAULT_INSTRUCT.format(language=LANGUAGE_NAMES[language])
    return instruct[:MAX_INSTRUCT_CHARS]


def voice_from_env() -> Voice:
    """Reads the voice settings; raises ConfigError with what is wrong."""
    speaker = speaker_from_env()
    ref_audio = os.environ.get("QWEN_TTS_REF_AUDIO", "").strip()
    if not ref_audio:
        return Voice(speaker=speaker)
    path = Path(ref_audio).expanduser()
    if not path.is_file():
        raise ConfigError(f"QWEN_TTS_REF_AUDIO points to no file: {path.name}")
    if path.stat().st_size > MAX_REF_AUDIO_BYTES:
        raise ConfigError("QWEN_TTS_REF_AUDIO is larger than 10 MB; 3 to 10 seconds of speech are enough")
    ref_text = os.environ.get("QWEN_TTS_REF_TEXT", "").strip()
    if not ref_text:
        raise ConfigError("QWEN_TTS_REF_TEXT is empty: the clone needs the transcript of the reference audio")
    return Voice(speaker=speaker, ref_audio=path, ref_text=ref_text)


def model_size_from_env(default: str) -> str:
    configured = os.environ.get("QWEN_TTS_MODEL", "").strip()
    if not configured:
        return default
    match = _MODEL_ID.fullmatch(configured)
    if not match:
        raise ConfigError(
            "QWEN_TTS_MODEL must be a Qwen3-TTS 12Hz model such as "
            f"Qwen/Qwen3-TTS-12Hz-1.7B-Base, not {configured!r}"
        )
    return match.group(1)


def model_id(voice: Voice, size: str) -> str:
    return f"Qwen/Qwen3-TTS-12Hz-{size}-{'Base' if voice.clone else 'CustomVoice'}"


def hf_token() -> str:
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        raise ConfigError("HF_TOKEN is not set (put it in .env at the repo root)")
    return token


def tts_token() -> str:
    """Token of the Qwen voice (TTS_BACKEND, every language but Swiss German):
    HF_TTS_TOKEN when set, else HF_TOKEN. The Swiss German voice always uses HF_TOKEN."""
    token = os.environ.get("HF_TTS_TOKEN", "").strip()
    return token or hf_token()


def tts_token_name() -> str:
    """The variable tts_token() read, for error messages."""
    return "HF_TTS_TOKEN" if os.environ.get("HF_TTS_TOKEN", "").strip() else "HF_TOKEN"


def pcm16_to_wav(pcm: bytes, sampling_rate: int) -> bytes:
    """Raw 16-bit little-endian mono samples as a WAV file, unchanged."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(int(sampling_rate))
        wav.writeframes(pcm[: len(pcm) // 2 * 2])
    return buffer.getvalue()


def encode_wav(samples: np.ndarray, sampling_rate: int) -> bytes:
    """Mono float samples in [-1, 1] as a 16-bit PCM WAV file."""
    samples = np.asarray(samples, dtype=np.float32).reshape(-1)
    return pcm16_to_wav((np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes(), sampling_rate)


def speed_from_env() -> float:
    """TTS_SPEED: 1.0 = as the model speaks, 1.2 = 20 % faster; 0.5 to 2.0."""
    configured = os.environ.get("TTS_SPEED", "").strip()
    if not configured:
        return 1.0
    try:
        speed = float(configured)
    except ValueError:
        speed = 0.0
    if not 0.5 <= speed <= 2.0:
        raise ConfigError(f"TTS_SPEED must be a number from 0.5 to 2.0, not {configured!r}")
    return speed


def _wsola(samples: np.ndarray, speed: float, sampling_rate: int) -> np.ndarray:
    """Time-stretch by WSOLA: faster or slower speech at the same pitch.

    Overlap-adds 30 ms frames taken from the input at `speed` times the output
    step; each frame is shifted by up to 10 ms to where it best continues the
    previous one, which avoids the echo of plain overlap-add.
    """
    frame = int(0.030 * sampling_rate)
    hop_out = frame // 2
    hop_in = hop_out * speed
    tolerance = int(0.010 * sampling_rate)
    window = np.hanning(frame)
    padded = np.concatenate([np.zeros(tolerance), samples, np.zeros(frame + tolerance + int(hop_in) + hop_out)])
    frames = int((len(samples) / speed) / hop_out) + 1
    output = np.zeros(frames * hop_out + frame)
    weight = np.zeros_like(output)
    previous = tolerance  # input position of the last frame used
    for k in range(frames):
        ideal = tolerance + int(round(k * hop_in))
        if k == 0:
            start = ideal
        else:
            continuation = padded[previous + hop_out : previous + hop_out + frame]
            region = padded[ideal - tolerance : ideal + tolerance + frame]
            start = ideal - tolerance + int(np.argmax(np.correlate(region, continuation, mode="valid")))
        output[k * hop_out : k * hop_out + frame] += padded[start : start + frame] * window
        weight[k * hop_out : k * hop_out + frame] += window
        previous = start
    length = int(round(len(samples) / speed))
    return (output / np.maximum(weight, 1e-3))[:length]


def change_speed(data: bytes, speed: float) -> bytes:
    """A 16-bit mono WAV spoken `speed` times as fast, at the same pitch."""
    if abs(speed - 1.0) < 0.01:
        return data
    with wave.open(io.BytesIO(data), "rb") as wav:
        if wav.getsampwidth() != 2 or wav.getnchannels() != 1:
            return data  # only the format the backends deliver
        sampling_rate = wav.getframerate()
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float64) / 32768
    if len(samples) < sampling_rate // 10:
        return data
    return encode_wav(_wsola(samples, speed, sampling_rate), sampling_rate)


def wav_seconds(data: bytes) -> float | None:
    """Length of a WAV file, None if it is not a WAV the standard library can read."""
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            return round(wav.getnframes() / wav.getframerate(), 2)
    except (wave.Error, EOFError, ZeroDivisionError):
        return None
