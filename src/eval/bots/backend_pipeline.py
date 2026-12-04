"""Evaluate the backend's answer harness (src/backend/pipeline.py) directly, without starting the server.

Same code path as POST /ask with text input: knowledge base, prompts, calculator in code and the
checks against invented numbers, with the model from LLM_NAME (default apertus-v1-5-70b) on
LLM_BASE_URL. Needs httpx and pydantic (versions in src/backend/uv.lock) and the .env settings.
For audio and the full API, use bots/backend_api.py against the running server.

  python3 src/eval/run_eval.py --bot src/eval/bots/backend_pipeline.py --suite official bill extended --label "..."
"""

import asyncio
import os
import sys
from pathlib import Path


def _import_pipeline():
    """The backend has its own calculator.py (and schemas.py ...), so its modules must not
    resolve to the evaluation's modules of the same name, which are already loaded."""
    backend = str(Path(__file__).resolve().parents[2] / "backend")
    shared = ("calculator", "schemas", "knowledge", "prompts", "wording", "pipeline")
    saved = {name: sys.modules.pop(name) for name in shared if name in sys.modules}
    sys.path.insert(0, backend)
    try:
        import pipeline as backend_pipeline
    finally:
        sys.path.remove(backend)
        for name in shared:  # the backend's modules stay referenced by pipeline itself
            sys.modules.pop(name, None)
        sys.modules.update(saved)
    return backend_pipeline


pipeline = _import_pipeline()


def respond(text=None, audio_path=None, language=None):
    if audio_path and not text:
        raise RuntimeError("backend_pipeline.py is text only; use bots/backend_api.py for audio")
    answer = asyncio.run(pipeline.answer(text, language, None))
    shown = answer.text
    if answer.uncertainty:
        shown += f"\n\n{answer.uncertainty}"
    if answer.next_step:
        shown += f"\n\n{answer.next_step}"
    calc = answer.calculation
    return {
        "answer": shown,
        "transcript": text,
        "sources": [{"title": s.title, "url": s.url} for s in answer.sources],
        "behavior": answer.type,
        "amounts": {"customer": calc.insured_pays_chf, "insurer": calc.insurer_pays_chf} if calc else None,
        "guardrails": list(answer.guardrails),  # the backend checks that changed the answer, compared with the judge
        "meta": {
            "model": f"backend pipeline: {os.environ.get('LLM_NAME', 'apertus-v1-5-70b')}",
            "language": answer.language,
            "uncertainty": answer.uncertainty,
            "next_step": answer.next_step,
            "calculation": calc.model_dump() if calc else None,
        },
    }
