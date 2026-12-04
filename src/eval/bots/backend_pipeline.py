"""Evaluate the backend's answer harness (src/backend/pipeline.py) directly, without starting the server.

Same code path as POST /ask with text input: knowledge base, prompts, calculator in code and the
checks against invented numbers, with the model from LLM_NAME (default apertus-v1-5-70b) on
LLM_BASE_URL. Needs httpx and pydantic (versions in src/backend/uv.lock) and the .env settings.
Cases may add a document (read with the backend's documents.py) and earlier turns (history).
For audio and the full API, use bots/backend_api.py against the running server.

The agent is tested as a black box with the model setup of the git-ignored .env, the same file
the server reads (LLM_NAME, LLM_NAME_SMALL, LLM_BASE_URL): the pipeline picks the model per step.
The setup is recorded as the model of each result.

  python3 src/eval/run_eval.py --bot src/eval/bots/backend_pipeline.py --suite official bill extended capabilities --runs 3 --label "..."
"""

import asyncio
import os
import sys
from pathlib import Path
from urllib.parse import urlparse


def _import_pipeline():
    """The backend has its own calculator.py (and schemas.py ...), so its modules must not
    resolve to the evaluation's modules of the same name, which are already loaded."""
    backend = str(Path(__file__).resolve().parents[2] / "backend")
    shared = ("calculator", "schemas", "knowledge", "prompts", "wording", "explanation", "pipeline", "documents")
    saved = {name: sys.modules.pop(name) for name in shared if name in sys.modules}
    sys.path.insert(0, backend)
    try:
        import documents as backend_documents
        import pipeline as backend_pipeline
        from schemas import Turn
    finally:
        sys.path.remove(backend)
        for name in shared:  # the backend's modules stay referenced by pipeline itself
            sys.modules.pop(name, None)
        sys.modules.update(saved)
    return backend_pipeline, backend_documents, Turn


pipeline, documents, Turn = _import_pipeline()


def _setup() -> str:
    """The agent's model setup as the backend reads it (the same .env as the server), for the
    results and history.csv: the endpoint host, the answer model and the optional small model."""
    host = urlparse(os.environ.get("LLM_BASE_URL", "")).hostname or "no endpoint"
    large = os.environ.get("LLM_NAME", "apertus-v1-5-70b")
    small = os.environ.get("LLM_NAME_SMALL")
    return f"backend pipeline: {large}" + (f" + {small} for the numbers" if small else "") + f" ({host})"


def respond(text=None, audio_path=None, language=None, document_path=None, history=None):
    """document_path: a file the customer sent with the question, read like POST /ask does;
    history: the earlier turns [{role, text}], as the frontend sends them."""
    if audio_path and not text:
        raise RuntimeError("backend_pipeline.py is text only; use bots/backend_api.py for audio")
    read = None
    if document_path:
        path = Path(document_path)
        read = asyncio.run(documents.read(path.read_bytes(), path.name))
    turns = [Turn(**turn) for turn in history or []]
    answer = asyncio.run(pipeline.answer(text, language, None, turns, read))  # the whole reading, as app.py passes it (part C)
    shown = answer.text
    if answer.uncertainty:
        shown += f"\n\n{answer.uncertainty}"
    if answer.next_step:
        shown += f"\n\n{answer.next_step}"
    calc = answer.calculation
    return {
        "answer": shown,
        "transcript": text,
        # The entry id is what the V3 check compares; the excerpt is for the judge.
        "sources": [{"id": s.id, "title": s.title, "url": s.url, "excerpt": s.excerpt} for s in answer.sources],
        "behavior": answer.type,
        "amounts": {"customer": calc.insured_pays_chf, "insurer": calc.insurer_pays_chf} if calc else None,
        "guardrails": list(answer.guardrails),  # the backend checks that changed the answer, compared with the judge
        "meta": {
            "model": _setup(),
            "language": answer.language,
            "uncertainty": answer.uncertainty,
            "next_step": answer.next_step,
            "calculation": calc.model_dump() if calc else None,
            "document": {"kind": read.kind, "pages": read.pages, "chars": len(read.text)} if read else None,
        },
    }
