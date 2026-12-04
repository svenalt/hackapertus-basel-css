"""Processing steps behind POST /ask. Both are placeholders for now.

Replace the function bodies with the real processing (speech recognition,
retrieval, Apertus call); app.py only relies on the signatures. Blocking code
such as faster-whisper or a synchronous HTTP client belongs in
fastapi.concurrency.run_in_threadpool so it does not stall other requests.
"""

from __future__ import annotations

import os

import httpx

from schemas import Answer, Transcript


class InvalidAudio(Exception):
    """The audio itself is the problem (undecodable, empty), not the service."""


async def transcribe(
    audio: bytes, filename: str, content_type: str | None, language: str | None
) -> Transcript:
    """Speech to text.

    With STT_URL set, the audio goes to the STT service in src/stt
    (POST /transcribe). Without it, a placeholder transcript comes back so the
    frontend can be built before speech recognition is wired in.
    """
    stt_url = os.environ.get("STT_URL")
    if not stt_url:
        return Transcript(text="(Platzhalter-Transkript: STT_URL ist nicht gesetzt)", language=language)

    async with httpx.AsyncClient(timeout=180) as client:
        response = await client.post(
            f"{stt_url.rstrip('/')}/transcribe",
            files={"file": (filename, audio, content_type or "application/octet-stream")},
            data={"language": language} if language else {},
        )
    if response.status_code == 422:
        raise InvalidAudio(response.json().get("detail", response.text))
    response.raise_for_status()
    result = response.json()
    return Transcript(text=result["text"], language=result.get("language"))


async def answer(question: str, language: str | None, session_id: str | None) -> Answer:
    """Question to sourced answer. Placeholder: echoes the question.

    session_id lets a follow-up ("meine Franchise ist 300") refer back to a
    clarifying question. Keep conversation state outside this process (e.g. a
    shared store) so the API stays horizontally scalable.
    """
    return Answer(
        text=f"(Platzhalter-Antwort) Frage erhalten: {question}",
        type="answer",
        uncertainty="Platzhalter: Die Verarbeitung ist noch nicht angebunden.",
    )
