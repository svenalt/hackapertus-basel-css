"""Quality test for the scope step: which questions get the fixed handover instead of an answer?

pipeline.answer checks whether the knowledge base covers a question
before it answers (pipeline._out_of_scope): the model sorts the question by
topic. For a topic outside the knowledge base, the reply is a fixed handover
and no answer is written. This script runs that step alone on
questions that an entry covers and on questions that none covers, and counts
both kinds of error: a covered question that is handed over loses a good
answer, and an uncovered one that passes is answered from what the model knows
by itself, as before.

Cases: eval_scope_cases.json and the cases of src/eval (all covered except the
ones that file names).

    cd src/backend
    uv run python eval_scope.py                 # with LLM_NAME
    uv run python eval_scope.py MODEL           # with this model
    uv run python eval_scope.py results.json    # and save the outcomes

Exit code 1 if a covered question is handed over.

Needs LLM_BASE_URL and LLM_API_KEY (.env at the repo root).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parents[2] / ".env")

import pipeline  # noqa: E402  (reads its configuration from the environment loaded above)
import prompts  # noqa: E402
from schemas import Turn  # noqa: E402

HERE = Path(__file__).parent
EVAL = HERE.parent / "eval"
PARALLEL = 8


def scope_cases() -> list[dict]:
    """Each case with expected: "covered", "refer" or "refuse" (the type of the handover), or "either"."""
    own = json.loads((HERE / "eval_scope_cases.json").read_text(encoding="utf-8"))
    cases = [{**case, "expected": "covered"} for case in own["covered"]]
    cases += [{**case, "expected": "refuse" if case["advice"] else "refer"} for case in own["not_covered"]]
    for name in ("test_cases.json", "test_cases_extended.json", "test_cases_sample_bill.json"):
        for case in json.loads((EVAL / name).read_text(encoding="utf-8"))["cases"]:
            expected = "covered"
            if case["id"] in own["eval"]["not_covered"]:
                expected = "refuse" if own["eval"]["not_covered"][case["id"]] else "refer"
            elif case["id"] in own["eval"]["either"]:
                expected = "either"
            cases.append({"id": case["id"], "question": case["reference_text"], "expected": expected})
    return cases


async def outcome(case: dict, model: str) -> tuple[str, str | None]:
    """covered, or the type of the handover, as pipeline._out_of_scope decides it; and the model's topic."""
    history = [Turn(**turn) for turn in case.get("history", [])]
    scope = await pipeline._topic(case["question"], history, model)
    if not scope:
        return "error", None
    if scope["thema"] not in prompts.OUT_OF_SCOPE_TOPICS:
        return "covered", scope["thema"]
    return ("refuse" if scope["empfehlung"] else "refer"), scope["thema"]


async def run(cases: list[dict], model: str) -> list[dict]:
    limit = asyncio.Semaphore(PARALLEL)

    async def one(case: dict) -> dict:
        async with limit:
            started = time.perf_counter()
            got, topic = await outcome(case, model)
            return {**case, "got": got, "topic": topic, "seconds": time.perf_counter() - started}

    return await asyncio.gather(*(one(case) for case in cases))


def report(results: list[dict], model: str) -> bool:
    """Prints the result; True if no covered question was handed over."""
    covered = [result for result in results if result["expected"] == "covered"]
    uncovered = [result for result in results if result["expected"] in ("refer", "refuse")]
    lost = [result for result in covered if result["got"] != "covered"]
    passed = [result for result in uncovered if result["got"] == "covered"]
    mistyped = [result for result in uncovered if result["got"] not in ("covered", result["expected"])]
    times = sorted(result["seconds"] for result in results)
    print(f"{model}: median {times[len(times) // 2]:.1f} s per call, longest {times[-1]:.1f} s")
    print(f"covered questions let through: {len(covered) - len(lost)}/{len(covered)}")
    print(f"uncovered questions handed over: {len(uncovered) - len(passed)}/{len(uncovered)}, {len(mistyped)} of them with the other type")
    for title, found in (("handed over, but covered", lost), ("let through, but not covered", passed), ("other type", mistyped)):
        for result in found:
            print(f"- {title}: {result['id']} (expected {result['expected']}, got {result['got']}, topic {result['topic']}) {result['question']}")
    for result in results:
        if result["expected"] == "either":
            print(f"- either way is fine: {result['id']} got {result['got']}")
    return not lost


async def main() -> None:
    arguments = sys.argv[1:]
    saved = next((argument for argument in arguments if argument.endswith(".json")), None)
    named = [argument for argument in arguments if argument != saved]
    model = named[0] if named else os.environ.get("LLM_NAME", "apertus-v1-5-70b")
    os.environ.update(CSS_APP_BACKEND="apertus")
    results = await run(scope_cases(), model)
    ok = report(results, model)
    print("PASS: no covered question handed over." if ok else "FAIL: a covered question was handed over.")
    if saved:
        Path(saved).write_text(json.dumps({"model": model, "cases": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    asyncio.run(main())
