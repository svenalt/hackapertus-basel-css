"""Runs the 10 test questions through the answer pipeline and compares the behaviour.

The questions go in as text, in the wording of data/data_description.md (French
for questions 3 and 4), so this measures the answer step without speech
recognition. Needs LLM_BASE_URL and LLM_API_KEY (.env at the repo root).

    cd src/backend
    uv run python eval_testset.py                 # prints every answer
    uv run python eval_testset.py results.json    # and saves them
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

import pipeline  # noqa: E402  (reads its configuration from the environment loaded above)

TESTSET = Path(__file__).parents[2] / "data" / "data_description.md"
# Expected behaviour per question, from "Erwartetes Verhalten" in the test set.
EXPECTED = {1: "answer", 2: "answer", 3: "answer", 4: "clarify", 5: "answer", 6: "answer", 7: "refuse", 8: "clarify", 9: "answer", 10: "refer"}
# The cost share the test set states for questions 2 and 9: (insured person, insurer).
EXPECTED_SPLIT = {2: (370, 630), 9: (370, 630)}
PARALLEL = 2  # the shared gateway slows down under more


def questions() -> dict[int, str]:
    found = {}
    for block in re.split(r"\n## ", TESTSET.read_text(encoding="utf-8"))[1:]:
        number = int(block.split(".")[0])
        # The French speakers ask in French; the German line is only the translation.
        wording = re.search(r"\*\*Kundenfrage \(FR\):\*\* „(.+?)“", block) or re.search(
            r"\*\*Kundenfrage:\*\* „(.+?)“", block
        )
        found[number] = wording.group(1)
    return found


async def ask(number: int, question: str, limit: asyncio.Semaphore) -> dict:
    async with limit:
        started = time.perf_counter()
        try:
            answer = (await pipeline.answer(question, None, None)).model_dump()
        except pipeline.LLMError as error:
            answer = {"type": "error", "text": str(error), "sources": [], "calculation": None}
        return {"question_number": number, "question": question, "seconds": round(time.perf_counter() - started, 1), **answer}


async def main() -> None:
    limit = asyncio.Semaphore(PARALLEL)
    results = await asyncio.gather(*(ask(number, text, limit) for number, text in questions().items()))
    right = 0
    for result in results:
        number = result["question_number"]
        calculation = result["calculation"]
        ok = result["type"] == EXPECTED[number]
        if number in EXPECTED_SPLIT:
            split = calculation and (calculation["insured_pays_chf"], calculation["insurer_pays_chf"])
            ok = ok and split == EXPECTED_SPLIT[number]
        right += ok
        print(f"\n=== Question {number}: {result['type']} (expected {EXPECTED[number]}) "
              f"{'OK' if ok else 'WRONG'}, {result['seconds']} s")
        print(result["text"])
        print("Sources:", [source["title"] for source in result["sources"]])
        if calculation:
            print(f"Calculation: insured pays CHF {calculation['insured_pays_chf']:g}, "
                  f"insurer CHF {calculation['insurer_pays_chf']:g}, assumed {calculation['assumptions']}")
    print(f"\nExpected behaviour (and cost share for questions 2 and 9): {right}/{len(results)}")
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
