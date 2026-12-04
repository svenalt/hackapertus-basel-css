import io
import wave

import numpy as np
import pytest

from common import ConfigError, change_speed, encode_wav, speed_from_env, wav_seconds

RATE = 24000


def tone(seconds: float, hertz: float = 220.0) -> bytes:
    t = np.arange(int(seconds * RATE)) / RATE
    return encode_wav(0.5 * np.sin(2 * np.pi * hertz * t), RATE)


def peak_hertz(data: bytes) -> float:
    with wave.open(io.BytesIO(data)) as wav:
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(float)
    spectrum = np.abs(np.fft.rfft(samples * np.hanning(len(samples))))
    return float(np.fft.rfftfreq(len(samples), 1 / RATE)[np.argmax(spectrum)])


def test_faster_speech_is_shorter_at_the_same_pitch():
    original = tone(4.0)
    faster = change_speed(original, 1.25)
    assert wav_seconds(faster) == pytest.approx(3.2, abs=0.02)
    assert peak_hertz(faster) == pytest.approx(220.0, abs=3)


def test_slower_speech_is_longer():
    assert wav_seconds(change_speed(tone(2.0), 0.8)) == pytest.approx(2.5, abs=0.02)


def test_speed_one_leaves_the_audio_untouched():
    original = tone(1.0)
    assert change_speed(original, 1.0) is original


def test_speed_setting(monkeypatch):
    assert speed_from_env() == 1.0
    monkeypatch.setenv("TTS_SPEED", "1.2")
    assert speed_from_env() == 1.2
    for wrong in ("3", "schnell", "0"):
        monkeypatch.setenv("TTS_SPEED", wrong)
        with pytest.raises(ConfigError, match="TTS_SPEED"):
            speed_from_env()
