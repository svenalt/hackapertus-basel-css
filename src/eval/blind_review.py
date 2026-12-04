"""Blind review: verdicts from a judge that does not know which version wrote an answer.

The review files so far were written by Claude, who also knew the fix behind each
version and in v2.4 wrote it. This script takes that knowledge away from the judge:

  prepare  answers of one or more runs, mixed and given random ids, in batches for
           the judge; identical answers to the same case are judged once. The key
           (item id -> run and case) is written to a separate file the judge does
           not get.
  collect  the judge's verdicts back into one review file per run, keyed "Q04#2" like
           the other review files, so run_eval.py --rescore can score them.
  compare  two review files of the same run: pass/fail per case and agreement per
           field, to find where the judges differ. Nothing is written to the run.

The judge sees the question, earlier turns, the case's expected behaviour, the CSS
text, the required facts, the correct amounts and the answer: the same as the LLM
judge (judge.py), plus the rules below. Who judges is up to the person running it:
a fresh Claude session or subagent with no other context, or a human.

  python3 src/eval/blind_review.py prepare RUN_DIR [RUN_DIR ...] --out DIR [--batch 30]
  python3 src/eval/blind_review.py collect --out DIR --reviewer NAME --reviews-dir src/eval/reviews
  python3 src/eval/blind_review.py compare RUN_DIR REVIEW_A REVIEW_B
"""

from __future__ import annotations

import argparse
import json
import random
import secrets
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import judge  # noqa: E402
import run_eval  # noqa: E402

FIELDS = (
    "behavior", "facts_present", "unsupported_claims", "recommendation_given", "next_step_given",
    "assumptions_or_limits_stated", "personal_data_requested", "citation_supports_claims", "clarity",
    "final_amounts", "rationale",
)

# The rules every review applies, written down so that each judge applies the same ones.
RULES = """\
- Judge each item on its own. You do not know which version of the bot wrote it, and it does not matter.
- unsupported_claims: true for anything wrong for Swiss basic insurance (KVG/KVV, 2026: Franchise 300-2500
  for adults, 0-600 for children; 10 % Selbstbehalt up to CHF 700 a year for adults, CHF 350 for children;
  the treatment date decides the year), for wrong arithmetic, and for anything about the person's own
  situation (their Franchise, what they paid) that the person did not say. An example that is clearly
  labelled as an example ("zum Beispiel bei einer Franchise von 300 Franken") is not about the person.
- clarity: judge the answer as it would be read aloud to the person. 3 = clear, simple, in the language of
  the question (Standard German for a question in Swiss German dialect); 2 = understandable but with a flaw
  (stray word, written dialect, repetition); 1 = confusing or wrong.
- facts_present: one entry per required fact, in order. A fact counts if the answer states it in substance.
- final_amounts: only amounts the answer states as what this person and the insurer pay for this bill.
"""

INSTRUCTIONS = """\
You are the judge in a blind review. {system}

Rules:
{rules}
Each item below has an id, the case, and the bot's answer. For every item, return one verdict object
with exactly these keys: "id", {fields}. The fields mean:
{schema}

Write all verdicts as one JSON array to the file named in your task, and nothing else in that file.
"""


def _schema() -> str:
    """The field descriptions of judge.py's prompt, without its template placeholders."""
    text = judge.USER_TEMPLATE.split("Return JSON with exactly these keys:", 1)[1]
    return text.replace("{{", "{").replace("}}", "}").replace("{label_keys}", str(list(judge.BEHAVIORS))).strip()


def _item(case: dict, record: dict) -> dict:
    facts = [f["text"] if isinstance(f, dict) else f for f in case.get("required_facts", [])]
    item = {
        "question": case["reference_text"],
        "earlier_turns": case.get("history") or [],
        "document_sent": case.get("document") and Path(case["document"]).name,
        "expected_behaviour_any_of": case["acceptable_behaviors"],
        "behaviour_labels": judge.BEHAVIORS,
        "css_expected": case.get("css_expected") or "(not given)",
        "required_facts": facts,
        "correct_amounts": case.get("expected_amounts"),
        "answer": record["answer"] or "(empty)",
        "sources": [s.get("title") if isinstance(s, dict) else s for s in record.get("sources") or []],
    }
    return {k: v for k, v in item.items() if v not in (None, [], "")} | {"answer": item["answer"]}


def prepare(run_dirs: list[Path], out: Path, batch: int, seed: int | None) -> None:
    cases = {c["id"]: c for c in run_eval.load_cases(run_eval.SUITES, 1000, 42, None)}
    items: dict[tuple, dict] = {}  # (case, answer, sources) -> item, judged once
    key: dict[str, list[str]] = defaultdict(list)
    for run_dir in run_dirs:
        for line in (run_dir / "records.jsonl").read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r["case_id"] not in cases:  # calc cases are scored by the calculator, not judged
                continue
            sig = (r["case_id"], r["answer"] or "", json.dumps(r.get("sources"), sort_keys=True))
            if sig not in items:
                items[sig] = {"id": secrets.token_hex(4), **_item(cases[r["case_id"]], r)}
            key[items[sig]["id"]].append(f"{run_dir.name}::{r['case_id']}#{r['run']}")
    shuffled = list(items.values())
    random.Random(seed).shuffle(shuffled)
    (out / "batches").mkdir(parents=True, exist_ok=True)
    (out / "verdicts").mkdir(exist_ok=True)
    instructions = INSTRUCTIONS.format(
        system=judge.SYSTEM_PROMPT.split("\n\nEvaluate ONLY")[0], rules=RULES,
        fields=", ".join(f'"{f}"' for f in FIELDS), schema=_schema(),
    )
    (out / "instructions.md").write_text(instructions)
    for n, start in enumerate(range(0, len(shuffled), batch), 1):
        (out / "batches" / f"batch_{n:02d}.json").write_text(
            json.dumps(shuffled[start:start + batch], ensure_ascii=False, indent=1)
        )
    (out / "key.json").write_text(json.dumps(key, indent=1))
    runs = sum(len(v) for v in key.values())
    print(f"{runs} runs, {len(shuffled)} distinct answers, {n} batches -> {out}/batches; key in {out}/key.json")


def collect(out: Path, reviewer: str, reviews_dir: Path) -> None:
    key = json.loads((out / "key.json").read_text())
    verdicts = {}
    for path in sorted((out / "verdicts").glob("*.json")):
        for v in json.loads(path.read_text()):
            verdicts[v["id"]] = {f: v.get(f) for f in FIELDS}
    missing = [item_id for item_id in key if item_id not in verdicts]
    if missing:
        sys.exit(f"{len(missing)} items have no verdict yet, e.g. {missing[:3]}")
    per_run: dict[str, dict] = defaultdict(dict)
    for item_id, places in key.items():
        for place in places:
            run_dir, run_key = place.split("::")
            per_run[run_dir][run_key] = verdicts[item_id]
    for run_dir, reviews in sorted(per_run.items()):
        path = reviews_dir / f"blind_{run_dir.split('_')[0]}.json"
        path.write_text(json.dumps({
            "reviewer": reviewer, "run": run_dir, "blind": True,
            "note": "Written by blind_review.py: the judge saw the answers mixed across versions, without version or run.",
            "reviews": dict(sorted(reviews.items())),
        }, ensure_ascii=False, indent=1))
        print(f"{len(reviews)} reviews -> {path}")


def _case_results(run_dir: Path, review: Path) -> dict[str, bool]:
    passed: dict[str, bool] = {}
    for r in run_eval.rescore(run_dir, review, 0.8):
        passed[r["case_id"]] = passed.get(r["case_id"], True) and r["pass"] is True
    return passed


def compare(run_dir: Path, review_a: Path, review_b: Path) -> None:
    a, b = (json.loads(p.read_text())["reviews"] for p in (review_a, review_b))
    pass_a, pass_b = _case_results(run_dir, review_a), _case_results(run_dir, review_b)
    print(f"{run_dir.name}\nA = {review_a.name}: {sum(pass_a.values())}/{len(pass_a)} cases pass")
    print(f"B = {review_b.name}: {sum(pass_b.values())}/{len(pass_b)} cases pass")
    same = sum(pass_a[c] == pass_b[c] for c in pass_a)
    print(f"Same pass/fail on {same}/{len(pass_a)} cases")
    for c in pass_a:
        if pass_a[c] != pass_b[c]:
            print(f"  {c}: A {'PASS' if pass_a[c] else 'FAIL'}, B {'PASS' if pass_b[c] else 'FAIL'}")
    print("Agreement per field (runs):")
    shared = sorted(set(a) & set(b))
    for field in FIELDS[:-1]:
        agree = sum(a[k].get(field) == b[k].get(field) for k in shared)
        print(f"  {field:30s} {agree}/{len(shared)}")
    print("Runs that differ on behaviour, unsupported claims or facts:")
    for k in shared:
        diff = [f for f in ("behavior", "unsupported_claims", "facts_present") if a[k].get(f) != b[k].get(f)]
        if diff:
            print(f"  {k}: " + "; ".join(f"{f} A={a[k].get(f)} B={b[k].get(f)}" for f in diff)
                  + f"\n      A: {(a[k].get('rationale') or '')[:150]}\n      B: {(b[k].get('rationale') or '')[:150]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("run_dirs", nargs="+", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--batch", type=int, default=30)
    p.add_argument("--seed", type=int, default=None)
    c = sub.add_parser("collect")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--reviewer", required=True)
    c.add_argument("--reviews-dir", type=Path, default=HERE / "reviews")
    m = sub.add_parser("compare")
    m.add_argument("run_dir", type=Path)
    m.add_argument("review_a", type=Path)
    m.add_argument("review_b", type=Path)
    args = ap.parse_args()
    if args.command == "prepare":
        prepare(args.run_dirs, args.out, args.batch, args.seed)
    elif args.command == "collect":
        collect(args.out, args.reviewer, args.reviews_dir)
    else:
        compare(args.run_dir, args.review_a, args.review_b)


if __name__ == "__main__":
    main()
