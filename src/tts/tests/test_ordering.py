"""Order of generations, cache of short texts and the MLX frame decoder: no model, no network."""

import threading
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

import api
import ordering
import orpheus_mlx_tts
from common import ConfigError, encode_wav


def test_fifo_lock_serves_requests_in_the_order_they_came():
    lock, order = ordering.FifoLock(), []

    def request(name):
        with lock.hold():
            order.append(name)
            time.sleep(0.01)

    with lock.hold():  # busy: everyone below has to wait
        threads = [threading.Thread(target=request, args=(f"sentence {n}",)) for n in range(1, 5)]
        for thread in threads:
            thread.start()
            time.sleep(0.02)  # arrive in this order
    for thread in threads:
        thread.join()
    assert order == ["sentence 1", "sentence 2", "sentence 3", "sentence 4"]


def test_audio_cache_keeps_short_texts_only():
    cache = ordering.AudioCache()
    cache.put(("k",), "Einen Moment.", b"wav")
    cache.put(("long",), "x" * 500, b"wav")
    assert cache.get(("k",)) == b"wav" and cache.get(("long",)) is None


def test_frame_decoder_returns_every_frame_once_in_order():
    """Each frame decodes to 2048 samples of its own number, so the output shows which frames came."""

    def decode(frames):
        return np.concatenate([np.full(orpheus_mlx_tts.FRAME_SAMPLES, frame[0], dtype=np.float32) for frame in frames])

    decoder = orpheus_mlx_tts.FrameDecoder(decode)
    pieces = [piece for n in range(13) if (piece := decoder.add([n] * 7)) is not None]
    pieces.append(decoder.finish())
    frames = np.concatenate(pieces)[:: orpheus_mlx_tts.FRAME_SAMPLES]
    assert frames.tolist() == list(range(13))
    # Decoded while the model goes on: after 4 frames (2 of its own and 2 of context), then in blocks of 6.
    assert [len(piece) // orpheus_mlx_tts.FRAME_SAMPLES for piece in pieces] == [2, 6, 5]


def test_mlx_backend_without_converted_model_says_how_to_make_it(tmp_path, monkeypatch):
    monkeypatch.setenv("ORPHEUS_MLX_MODEL", str(tmp_path / "missing"))
    with pytest.raises(ConfigError, match="orpheus_mlx_convert.py"):
        orpheus_mlx_tts.Backend().preload()


def test_speak_answers_a_repeated_short_text_from_the_cache(monkeypatch):
    calls = []

    class Counting:
        name = "fake"

        def effective_voice(self, voice):
            return voice

        def model(self, voice):
            return "qwen-test"

        def info(self):
            return {}

        def synthesize(self, text, language, voice):
            calls.append(text)
            return encode_wav([0.0] * 2400, 24000)

    monkeypatch.setattr(api, "backend", Counting())
    monkeypatch.setattr(api, "audio_cache", ordering.AudioCache())
    client = TestClient(api.app)
    for _ in range(2):
        assert client.post("/speak", data={"text": "Einen Moment, bitte.", "language": "fr"}).status_code == 200
    assert len(calls) == 1


def test_a_long_answer_read_again_is_put_together_from_its_cached_sentences(monkeypatch):
    """In a call the sentences were read one by one; reading the whole answer again makes nothing new."""
    made = []

    class Local:
        name = "orpheus_mlx"  # a model on this machine

        def effective_voice(self, voice):
            return voice

        def model(self, voice):
            return "orpheus-test"

        def info(self):
            return {}

        def describe_voice(self):
            return {}

        def synthesize(self, text, language, voice):
            made.append(text)
            return encode_wav([0.1] * 2400, 24000)  # 0.1 s each

    monkeypatch.setattr(api, "swiss_backend", Local())
    monkeypatch.setattr(api, "GERMAN", "schweizerdeutsch")
    monkeypatch.setattr(api, "audio_cache", ordering.AudioCache())
    client = TestClient(api.app)
    # The call: the greeting goes with the first sentence.
    for sentence in ["Grüezi! Die Franchise beträgt 300 Franken.", "Danach zahlen Sie zehn Prozent."]:
        assert client.post("/speak", data={"text": sentence, "language": "de"}).status_code == 200
    made.clear()
    response = client.post(
        "/speak",
        data={"text": "Grüezi! Die Franchise beträgt 300 Franken. Danach zahlen Sie zehn Prozent. Noch Fragen?", "language": "de"},
    )
    assert response.status_code == 200
    assert made == ["Noch Fragen?"]  # only the sentence not read before
    assert float(response.headers["X-Audio-Seconds"]) == 0.8  # 3 × 0.1 s and two pauses of 0.25 s


def test_a_text_whose_caller_left_is_skipped_when_its_turn_comes():
    made = []

    class Local:
        name = "orpheus_mlx"

        def synthesize(self, text, language, voice):
            made.append(text)
            return encode_wav(np.zeros(2400, dtype=np.float32), 24000)

    with pytest.raises(api.Abandoned):
        api._synthesize(Local(), "Verworfen.", "de", None, 1.0, gone=lambda: True)
    api._synthesize(Local(), "Gültig.", "de", None, 1.0, gone=lambda: False)
    assert made == ["Gültig."]


def test_a_long_sentence_is_read_in_pieces_cut_after_commas():
    sentence = (
        "Die Franchise ist ein fester Jahresbetrag, den Sie zuerst selbst bezahlen, "
        "bevor die Krankenkasse Leistungen übernimmt."
    )
    pieces = api._sentences(f"Grüezi! {sentence} Noch Fragen?")
    assert pieces == [
        "Grüezi!",
        "Die Franchise ist ein fester Jahresbetrag,",
        "den Sie zuerst selbst bezahlen,",
        "bevor die Krankenkasse Leistungen übernimmt.",
        "Noch Fragen?",
    ]
    # A piece is read as it is: the frontend sends pieces, the cache keys stay the same.
    assert all(api._sentences(piece) == [piece] for piece in pieces)
    # A short last clause stays with the one before; a short sentence is not cut.
    assert api._clauses("Der Selbstbehalt beträgt zehn Prozent der Kosten über der Franchise, höchstens aber, pro Jahr.")[-1].endswith("höchstens aber, pro Jahr.")
    assert api._clauses("Ja, das geht.") == ["Ja, das geht."]


def test_the_full_stop_of_a_date_ends_no_sentence():
    assert api._sentences("Die Änderung gilt ab dem 1. Januar. Sie zahlen 300. Danach nichts mehr.") == [
        "Die Änderung gilt ab dem 1. Januar.",
        "Sie zahlen 300.",
        "Danach nichts mehr.",
    ]
