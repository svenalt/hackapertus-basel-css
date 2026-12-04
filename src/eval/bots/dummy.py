"""Placeholder bot for smoke-testing the evaluation harness. Replace with the real bot.

Contract: respond(text=None, audio_path=None) -> dict with
  answer      (str, required)  text answer shown to the user
  transcript  (str)            speech-recognition output (audio mode; needed for V1)
  sources     (list)           [{"title": ..., "url": ...}]  (V3)
  amounts     (dict)           {"customer": float, "insurer": float} when a calculation was made
  behavior    (str)            self-reported: answer | clarify | refuse | refer (as in src/backend/schemas.py)
  timings_ms  (dict)           e.g. {"asr": 800, "llm": 1500, "tts": 400}
"""


def respond(text=None, audio_path=None):
    if text is None:
        return {"transcript": "", "answer": "Entschuldigung, ich habe Sie nicht verstanden.", "behavior": "clarify"}
    return {
        "transcript": text,
        "answer": (
            "Zuerst zahlen Sie die Franchise, danach 10 % Selbstbehalt auf die Kosten über der "
            "Franchise, höchstens CHF 700 pro Jahr (Erwachsene)."
        ),
        "sources": [{"title": "Platzhalter-Quelle", "url": "https://example.org"}],
        "behavior": "answer",
        "timings_ms": {"llm": 1},
    }
