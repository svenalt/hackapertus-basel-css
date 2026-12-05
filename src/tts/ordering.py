"""What /speak needs around a model on this machine (ORPHEUS_BACKEND=mlx or local).

- FifoLock: the model reads one text at a time, in the order the requests came.
  The conversation asks for all sentences of an answer at once, in order, so
  they are made in that order and the first is ready first.
- AudioCache: answers for short texts are kept, so the filler phrases the
  conversation asks for at the start of every call cost nothing after the first time,
  and an answer read sentence by sentence in a call can be put together again from its
  sentences when it is read aloud a second time (api.py).
- join_wavs: WAVs of the same format one after the other, with a short pause between.
"""

from __future__ import annotations

import io
import itertools
import threading
import wave
from collections import OrderedDict
from contextlib import contextmanager

from common import TTSError, pcm16_to_wav


class FifoLock:
    def __init__(self):
        self._condition = threading.Condition()
        self._tickets = itertools.count()
        self._serving = 0

    @contextmanager
    def hold(self):
        with self._condition:
            ticket = next(self._tickets)
            while ticket != self._serving:
                self._condition.wait()
        try:
            yield
        finally:
            with self._condition:
                self._serving += 1
                self._condition.notify_all()


class AudioCache:
    MAX_ENTRIES = 256  # sentences of the last answers and the filler phrases
    MAX_TEXT_CHARS = 300

    def __init__(self):
        self._entries: OrderedDict[tuple, bytes] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: tuple) -> bytes | None:
        with self._lock:
            if key in self._entries:
                self._entries.move_to_end(key)
                return self._entries[key]
        return None

    def put(self, key: tuple, text: str, audio: bytes) -> None:
        if len(text) > self.MAX_TEXT_CHARS:
            return
        with self._lock:
            self._entries[key] = audio
            self._entries.move_to_end(key)
            while len(self._entries) > self.MAX_ENTRIES:
                self._entries.popitem(last=False)


def join_wavs(parts: list[bytes], pause_seconds: float = 0.25) -> bytes:
    """16-bit mono WAVs of one sampling rate as one, with `pause_seconds` of silence between."""
    pcm, rate = [], None
    for data in parts:
        with wave.open(io.BytesIO(data), "rb") as wav:
            if wav.getsampwidth() != 2 or wav.getnchannels() != 1 or rate not in (None, wav.getframerate()):
                raise TTSError("the sentences came in different audio formats")
            rate = wav.getframerate()
            pcm.append(wav.readframes(wav.getnframes()))
    silence = b"\x00\x00" * int(pause_seconds * (rate or 24000))
    return pcm16_to_wav(silence.join(pcm), rate or 24000)
