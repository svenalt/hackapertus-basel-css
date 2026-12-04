"""Evaluate the real voicebot through the backend API (src/backend, POST /ask).

Text mode sends the question as the form field `text`; audio mode uploads the .wav as `audio`,
so the whole chain (speech recognition + answer) is tested. The case's language goes along as the
app language (`language`, required by the API). The structured answer of the API (type, sources,
uncertainty, next_step, guardrails, timings) is mapped onto the evaluation's bot response.

Settings (environment variables):
  BOT_API_URL   backend address (default http://localhost:8000)
  API_KEY       sent as X-API-Key when set (same variable as the backend's)

Start the backend first (see src/backend/README.md), then:
  python3 src/eval/run_eval.py --bot src/eval/bots/backend_api.py --suite official bill extended --label "..."
  python3 src/eval/run_eval.py --bot src/eval/bots/backend_api.py --mode audio --suite official --label "..."
"""

import json
import mimetypes
import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path

URL = os.environ.get("BOT_API_URL", "http://localhost:8000").rstrip("/") + "/ask"
TIMEOUT = 600  # speech recognition on a laptop can take minutes per file
API_LANGUAGES = {"de", "fr", "it", "en"}  # src/backend/schemas.py Language


def _multipart(fields: dict, files: dict) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    for name, path in files.items():
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{Path(path).name}"\r\n'
                     f"Content-Type: {ctype}\r\n\r\n".encode() + Path(path).read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def app_language(language):
    """The API's required `language` field (de, fr, it, en) for a test case's language.

    Swiss German cases (gsw) run in a German app; the backend answers in the language of the question.
    """
    return language if language in API_LANGUAGES else "de"


def respond(text=None, audio_path=None, language=None):
    fields = {"language": app_language(language)}
    if text:
        fields["text"] = text
    body, ctype = _multipart(fields, {"audio": audio_path} if audio_path else {})
    headers = {"Content-Type": ctype}
    if os.environ.get("API_KEY"):
        headers["X-API-Key"] = os.environ["API_KEY"]
    request = urllib.request.Request(URL, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"backend error {e.code}: {e.read().decode(errors='replace')[:300]}") from e

    answer = data["answer"]
    # What the user sees: the answer, plus the knowledge limits and next step the API returns.
    shown = answer["text"]
    if answer.get("uncertainty"):
        shown += f"\n\n{answer['uncertainty']}"
    if answer.get("next_step"):
        shown += f"\n\n{answer['next_step']}"
    return {
        "answer": shown,
        "transcript": (data.get("transcript") or {}).get("text") if audio_path else text,
        "sources": answer.get("sources") or [],
        "behavior": answer.get("type"),
        # The backend's checks in code that changed the model's answer (schemas.py Guardrail).
        "guardrails": answer.get("guardrails") or [],
        # The backend computes bills in code (calculator.py): use its numbers for the CALC check.
        "amounts": {"customer": c["insured_pays_chf"], "insurer": c["insurer_pays_chf"]}
                   if (c := answer.get("calculation")) else None,
        "timings_ms": {k.removesuffix("_seconds"): round(v * 1000) for k, v in (data.get("timings") or {}).items()},
        "meta": {"api": URL.rsplit("/", 1)[0], "uncertainty": answer.get("uncertainty"),
                 "next_step": answer.get("next_step")},
    }
