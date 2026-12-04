"""Quality test for LLM_NAME_SMALL: does the small model cost anything where the pipeline uses it?

pipeline.answer copies the amounts out of what the person said in a short call
before the answer, and the calculation in code follows from them. With
LLM_NAME_SMALL that call goes to a small model for a first question without a
document (pipeline._numbers_model), which is several times faster. This script
runs both configurations on the same cases and compares what the pipeline makes
of the model's output with what is expected: the cost share of the bill, a
deductible that does not exist, or no calculation.

Cases: eval_small_model_cases.json, the cases of src/eval with digits in the
question, and generated calculation questions.

    cd src/backend
    uv run python eval_small_model.py                            # LLM_NAME_SMALL against LLM_NAME
    uv run python eval_small_model.py swiss-ai/Apertus-v1.5-8B   # this small model
    uv run python eval_small_model.py --all                      # see below
    uv run python eval_small_model.py results.json               # and save the outcomes

Exit code 1 if the configuration with the small model gets fewer cases right
than the large model alone.

--all asks what the small model could do beyond that: it gets every case, also
follow-up turns and documents, and the check for a missing document, which the
pipeline leaves to the large model. Run it before widening pipeline._numbers_model.

Needs LLM_BASE_URL and LLM_API_KEY (.env at the repo root).
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import re
import sys
import time
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parents[2] / ".env")

import pipeline  # noqa: E402  (reads its configuration from the environment loaded above)
import prompts  # noqa: E402
from calculator import cost_share  # noqa: E402

HERE = Path(__file__).parent
EVAL = HERE.parent / "eval"
CALC_CASES = 30  # generated calculation questions (src/eval/calculator.py), same seed every run
PARALLEL = 4


def _eval_calculator():
    """src/eval/calculator.py under another name: the backend has a calculator module of its own."""
    spec = importlib.util.spec_from_file_location("eval_calculator", EVAL / "calculator.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look their module up there
    spec.loader.exec_module(module)
    return module


def number_cases() -> list[dict]:
    """Hand-written cases, the eval cases with digits in the question, and generated calculation questions."""
    cases = json.loads((HERE / "eval_small_model_cases.json").read_text(encoding="utf-8"))["numbers"]
    for name in ("test_cases.json", "test_cases_extended.json", "test_cases_sample_bill.json"):
        loaded = json.loads((EVAL / name).read_text(encoding="utf-8"))
        for case in loaded["cases"] if isinstance(loaded, dict) else loaded:
            if re.search(r"\d", case["reference_text"]):
                amounts = case.get("expected_amounts")
                expected = {"insured": amounts["customer"]} if amounts else "none"
                cases.append({"id": case["id"], "stated": [case["reference_text"]], "expected": expected})
    for case in _eval_calculator().generate_calc_cases(CALC_CASES):
        expected = {"insured": case["expected_amounts"]["customer"]}
        cases.append({"id": case["id"], "stated": [case["reference_text"]], "expected": expected})
    return cases


def expected_outcome(expected) -> tuple:
    if expected == "none":
        return ("none",)
    if "impossible" in expected:
        return ("impossible", Decimal(str(expected["impossible"])), expected["language"])
    if "insured" in expected:
        return ("split", Decimal(str(expected["insured"])))
    split = expected["split"]
    share = cost_share(
        Decimal(str(split["rechnung"])),
        Decimal(str(split["franchise"])),
        Decimal(str(split.get("angerechnet", 0))),
        Decimal(str(split.get("selbstbehalt", 0))),
        child=split.get("kind", False),
    )
    return ("split", share.insured_pays)


async def numbers_outcome(case: dict, model: str) -> tuple:
    """What pipeline.answer makes of the model's numbers for this case, with the same functions."""
    stated, document = case["stated"], case.get("document")
    own = "\n".join(stated)
    given = "\n".join(stated + ([document] if document else []))
    try:
        numbers = await pipeline._chat_json(  # the same prompt, schema and limit as pipeline.answer
            prompts.NUMBERS_DOCUMENT_SYSTEM if document else prompts.NUMBERS_SYSTEM,
            prompts.numbers_user(stated, case.get("asked"), document),
            prompts.NUMBERS_DOCUMENT_SCHEMA if document else prompts.NUMBERS_SCHEMA,
            "zahlen",
            max_tokens=1500 if document else 150,
            model=model,
        )
    except pipeline.LLMError as error:
        return ("error", str(error)[:80])
    impossible = pipeline._impossible_deductible(numbers, own)
    if impossible is not None:
        return ("impossible", impossible, numbers.get("sprache"))
    bill = pipeline._split_bill(numbers, given, own)
    return ("split", bill[0].insured_pays) if bill else ("none",)


async def document_outcome(case: dict, model: str) -> tuple:
    try:
        check = await pipeline._chat_json(
            prompts.DOCUMENT_SYSTEM, case["question"], prompts.DOCUMENT_SCHEMA, "dokument", max_tokens=50, model=model
        )
    except pipeline.LLMError as error:
        return ("error", str(error)[:80])
    expected = check.get("dokument_erwartet") is True
    # The language only matters for the fixed request to send the document.
    return (expected, check.get("sprache")) if expected else (False,)


async def run(cases: list[dict], outcome, large: str, small_for) -> list[dict]:
    """Every case with the large model, and with the model small_for(case) names if that is another one."""
    limit = asyncio.Semaphore(PARALLEL)

    async def timed(case: dict, model: str) -> tuple[tuple, float]:
        async with limit:
            started = time.perf_counter()
            return await outcome(case, model), time.perf_counter() - started

    async def one(case: dict) -> dict:
        small = small_for(case)
        got_large, seconds_large = await timed(case, large)
        # The same model would be the same call: its result counts for both configurations.
        got_small, seconds_small = (got_large, seconds_large) if small == large else await timed(case, small)
        return {
            "id": case["id"],
            "note": case.get("note", ""),
            "expected": case["outcome"],
            "small_model_used": small != large,
            "got": {"large": got_large, "small": got_small},
            "seconds": {"large": seconds_large, "small": seconds_small},
        }

    return await asyncio.gather(*(one(case) for case in cases))


def report(task: str, results: list[dict], names: dict[str, str]) -> bool:
    """Prints the comparison; True if the configuration with the small model got at least as many cases right."""
    used = [result for result in results if result["small_model_used"]]
    print(f"\n=== {task}: {len(results)} cases, the small model answers {len(used)} of them")
    right = {}
    for size, name in names.items():
        right[size] = sum(result["got"][size] == result["expected"] for result in results)
        times = sorted(result["seconds"][size] for result in used) or [0.0]
        print(f"{name}: {right[size]}/{len(results)} right, median {times[len(times) // 2]:.1f} s per call on those {len(used)}")
    for result in results:
        marks = {size: result["got"][size] == result["expected"] for size in names}
        if all(marks.values()):
            continue
        which = "worse with the small model" if marks["large"] else ("better with the small model" if marks["small"] else "wrong with both")
        print(f"- {result['id']} ({which}) {result['note']}")
        print(f"    expected {show(result['expected'])}; large: {show(result['got']['large'])}; small: {show(result['got']['small'])}")
    return right["small"] >= right["large"]


def show(outcome: tuple) -> str:
    return " ".join(f"{part:f}" if isinstance(part, Decimal) else str(part) for part in outcome)


async def main() -> None:
    arguments = sys.argv[1:]
    everything = "--all" in arguments
    saved = next((argument for argument in arguments if argument.endswith(".json")), None)
    named = [argument for argument in arguments if argument != "--all" and argument != saved]
    large = os.environ.get("LLM_NAME", "apertus-v1-5-70b")
    small = named[0] if named else os.environ.get("LLM_NAME_SMALL")
    if not small or small == large:
        sys.exit("name the small model: set LLM_NAME_SMALL or pass it as an argument")
    os.environ.update(CSS_APP_BACKEND="apertus", LLM_NAME_SMALL=small)
    names = {"large": f"{large} alone", "small": f"with {small}"}

    numbers = number_cases()
    for case in numbers:
        case["outcome"] = expected_outcome(case["expected"])
    # As the pipeline chooses, or the small model for every case.
    choose = (lambda case: small) if everything else (lambda case: pipeline._numbers_model(case["stated"], case.get("document")))
    results = {"numbers": await run(numbers, numbers_outcome, large, choose)}
    if everything:
        documents = json.loads((HERE / "eval_small_model_cases.json").read_text(encoding="utf-8"))["documents"]
        for case in documents:
            assert prompts.DOCUMENT_CUE.search(case["question"]), f"{case['id']}: no word for sending, the check would not run"
            case["outcome"] = (True, case["language"]) if case["expected"] else (False,)
        results["documents"] = await run(documents, document_outcome, large, lambda case: small)

    ok = [report(task, found, names) for task, found in results.items()]
    if everything:
        print("\n--all: the small model on every case, not as the pipeline uses it.")
    print("PASS: not worse with the small model." if all(ok) else "FAIL: worse with the small model.")
    if saved:
        Path(saved).write_text(
            json.dumps({"large": large, "small": small, "all": everything, **results}, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
    sys.exit(0 if all(ok) else 1)


if __name__ == "__main__":
    asyncio.run(main())
