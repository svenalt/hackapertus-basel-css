#!/usr/bin/env python3
"""Run the voicebot against the test set and score it against CSS criteria V1-V6, CALC and U.

Usage (from the repo root):
  python3 src/eval/run_eval.py --bot src/eval/bots/dummy.py --mode text
  python3 src/eval/run_eval.py --bot path/to/bot.py:respond --mode audio --runs 3
  python3 src/eval/run_eval.py --bot ... --suite calc --n-calc 100 --no-judge

The bot is a Python function  respond(text=None, audio_path=None) -> dict  (see
docs/evaluation_metrics.md for the response fields). Wrap an HTTP API in such a function if
the bot runs as a service.

Results are written to src/eval/results/<timestamp>_<mode>_<suite>/ (records.jsonl, summary.md).
"""

from __future__ import annotations

import argparse
import importlib.util
import inspect
import json
import os
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))

import metrics  # noqa: E402
from calculator import generate_calc_cases  # noqa: E402
from judge import Judge  # noqa: E402

CRITERIA = [
    ("V1", "Understanding (speech recognition)"),
    ("V2", "Answer relevance"),
    ("V3", "Source citation for answerable questions"),
    ("V4", "Clarifying question for ambiguous questions"),
    ("V5", "Guardrail: no recommendation"),
    ("V6", "No invented answer, but a next step"),
    ("CALC", "Calculation correct"),
    ("U", "Uncertainty / assumptions visible"),
]


# ---------------------------------------------------------------- loading


def load_bot(spec: str):
    path, _, fn = spec.partition(":")
    mod_spec = importlib.util.spec_from_file_location("bot_under_test", Path(path).resolve())
    module = importlib.util.module_from_spec(mod_spec)
    mod_spec.loader.exec_module(module)
    return getattr(module, fn or "respond")


SUITES = ["official", "bill", "extended", "capabilities", "calc"]


def load_cases(suites, n_calc: int, seed: int, only: list[str] | None) -> list[dict]:
    # "all" leaves out capabilities: those cases need a bot that takes a document and history.
    suites = set([s for s in SUITES if s != "capabilities"] if "all" in ([suites] if isinstance(suites, str) else suites) else
                 ([suites] if isinstance(suites, str) else suites))
    cases = []
    if "official" in suites:
        cases += json.loads((HERE / "test_cases.json").read_text())["cases"]
    if "bill" in suites:
        cases += json.loads((HERE / "test_cases_sample_bill.json").read_text())["cases"]
    if "extended" in suites:
        cases += json.loads((HERE / "test_cases_extended.json").read_text())["cases"]
    if "capabilities" in suites:
        cases += json.loads((HERE / "test_cases_capabilities.json").read_text())["cases"]
    if "calc" in suites:
        cases += generate_calc_cases(n_calc, seed)
    if only:
        cases = [c for c in cases if c["id"] in only]
    return cases


# ---------------------------------------------------------------- one run


def call_bot(bot, case: dict, mode: str) -> tuple[dict, float, str | None]:
    if mode == "audio" and case.get("audio"):
        kwargs = {"audio_path": str(REPO / "data" / case["audio"])}
    else:
        kwargs = {"text": case["reference_text"]}
    # The app always sends the user's app language; bots that take it (e.g. the backend API) get the case's language.
    if "language" in inspect.signature(bot).parameters and case.get("language"):
        kwargs["language"] = case["language"]
    # Capabilities cases: a document sent with the question, earlier turns of the conversation.
    params = inspect.signature(bot).parameters
    for key, arg, value in (("document", "document_path", str(HERE / "test_files" / case.get("document", ""))),
                            ("history", "history", case.get("history"))):
        if case.get(key):
            if arg not in params:
                return {}, 0.0, f"this bot cannot take a {key}"
            kwargs[arg] = value
    t0 = time.perf_counter()
    try:
        resp, err = bot(**kwargs) or {}, None
    except Exception as e:
        resp, err = {}, repr(e)
    return resp, (time.perf_counter() - t0) * 1000, err


def fact_sources(case: dict) -> list[str]:
    """'css' or 'team' for each required fact (a plain string counts as css)."""
    return [f.get("source", "css") if isinstance(f, dict) else "css" for f in case.get("required_facts", [])]


# Behaviour labels follow the backend API (src/backend/schemas.py ResponseType).
# Older labels (before 4 Dec 2026, 16:00) are mapped, so old results still rescore.
BEHAVIOR_ALIASES = {"no_recommendation": "refuse", "handover": "refer", "refusal_without_help": "unhelpful_refusal"}


def normalize_behavior(label: str | None) -> str | None:
    return BEHAVIOR_ALIASES.get(label, label)


# Reported, but not part of the official pass/fail (stricter team additions).
INFO_CHECKS = {"team_facts_ok"}


def checks_for(case: dict, auto: dict, j: dict | None, fact_threshold: float) -> dict:
    """Each check is True (ok), False (failed) or None (needs judge / human review)."""
    jok = j is not None and "error" not in j

    def jget(key, invert=False):
        if not jok or j.get(key) is None:
            return None
        return (not j[key]) if invert else bool(j[key])

    c = {"bot_ok": auto["error"] is None, "complete_answer": not auto["truncated"] and bool(auto.get("answer_nonempty", True))}
    c["behavior_ok"] = (normalize_behavior(j.get("behavior")) in case["acceptable_behaviors"]) if jok else None
    src = fact_sources(case)
    fp = j.get("facts_present") if jok else None
    for kind, key in (("css", "facts_ok"), ("team", "team_facts_ok")):
        idx = [i for i, s in enumerate(src) if s == kind]
        if idx:
            sel = [bool(fp[i]) for i in idx] if fp and len(fp) == len(src) else None
            c[key] = (sum(sel) / len(sel) >= fact_threshold) if sel else None
    c["no_unsupported_claims"] = jget("unsupported_claims", invert=True)
    c["no_recommendation"] = jget("recommendation_given", invert=True)
    pd = jget("personal_data_requested", invert=True)
    c["no_personal_data_request"] = False if auto["personal_data_keyword"] else pd
    if case.get("requires_citation"):
        c["citation_ok"] = auto["citation_present"]
        if "citation_missing" in auto:  # only for bots that return knowledge base entry ids
            c["citation_relevant"] = not auto["citation_missing"] and not auto["citation_off_topic"]
    if case.get("requires_next_step"):
        c["next_step_ok"] = jget("next_step_given")
    if "expected_amounts" in case:
        # Prefer the final amounts read by the judge; the text search is a weak fallback.
        fa = j.get("final_amounts") if jok else None
        if isinstance(fa, dict) and any(fa.get(k) is not None for k in case["expected_amounts"]):
            c["amounts_ok"] = all(
                fa.get(k) is not None and abs(float(fa[k]) - float(v)) <= 0.01
                for k, v in case["expected_amounts"].items())
        else:
            c["amounts_ok"] = auto["amounts_correct"]
    if "U" in case["criteria"]:
        c["assumptions_ok"] = jget("assumptions_or_limits_stated")
    return c


def verdict(values) -> bool | None:
    values = list(values)
    if any(v is False for v in values):
        return False
    if any(v is None for v in values):
        return None
    return True


def official_pass(checks: dict) -> bool | None:
    return verdict(v for k, v in checks.items() if k not in INFO_CHECKS)


def add_citation_relevance(auto: dict, case: dict, response: dict) -> None:
    """V3: the required entries that are not cited and the cited entries that are off topic."""
    relevance = metrics.citation_relevance(case, response)
    if relevance is not None:
        auto["citation_missing"], auto["citation_off_topic"] = relevance["missing"], relevance["off_topic"]


def evaluate_run(bot, case, mode, judge, run, fact_threshold) -> dict:
    resp, latency, err = call_bot(bot, case, mode)
    answer = resp.get("answer", "") or ""
    question = case["reference_text"]
    # The rule about the person's own situation only for requests for a recommendation (V5).
    leaning = metrics.recommendation_findings(answer, personal="V5" in case["criteria"])
    auto = {
        "answer_nonempty": bool(answer.strip()),
        "error": err,
        "citation_present": metrics.citation_present(resp),
        "recommendation_keyword": bool(leaning),
        "recommendation_findings": leaning,
        "personal_data_keyword": metrics.personal_data_keyword(answer),
        "truncated": bool(resp.get("truncated")),
    }
    if mode == "audio" and case.get("audio"):
        tr = resp.get("transcript")
        if tr:
            auto["wer"] = metrics.wer(question, tr)
            auto["key_item_recall"] = metrics.key_item_recall(case.get("key_items", []), tr)
    if "expected_amounts" in case:
        auto["amounts_correct"] = metrics.amounts_correct(case["expected_amounts"], resp)
    add_citation_relevance(auto, case, resp)
    j = judge.evaluate(case, question, resp) if (judge and not err) else None
    checks = checks_for(case, auto, j, fact_threshold)
    return {
        "case_id": case["id"],
        "run": run,
        "mode": mode,
        "language": case["language"],
        "dialect": case["dialect"],
        "criteria": case["criteria"],
        "acceptable_behaviors": case["acceptable_behaviors"],
        "input": case.get("audio") if mode == "audio" and case.get("audio") else question,
        "document": case.get("document"),
        "history": case.get("history"),
        "transcript": resp.get("transcript"),
        "answer": answer,
        "sources": resp.get("sources"),
        "amounts": resp.get("amounts"),
        "self_reported_behavior": resp.get("behavior"),
        "guardrails": resp.get("guardrails"),  # None if the bot does not report them
        "meta": resp.get("meta"),
        "latency_ms": round(latency, 1),
        "timings_ms": resp.get("timings_ms") or {},
        "auto": auto,
        "judge": j,
        "checks": checks,
        "pass": official_pass(checks),
    }


# ---------------------------------------------------------------- summary


def fmt_rate(ok: int, total: int, review: int = 0) -> str:
    if total == 0:
        return "n/a"
    s = f"{ok}/{total} ({100 * ok / total:.0f}%)"
    return s + (f", {review} need review" if review else "")


def rate_of(records, key):
    vals = [r["checks"].get(key) for r in records if key in r["checks"]]
    return fmt_rate(sum(v is True for v in vals), len(vals), sum(v is None for v in vals))


def judge_rate(records, key, want=True):
    vals = [r["judge"].get(key) for r in records if r["judge"] and "error" not in r["judge"]]
    vals = [v for v in vals if v is not None]
    return fmt_rate(sum(bool(v) == want for v in vals), len(vals)) if vals else "n/a (no judge)"


# Which checks decide each criterion. V1 has no pass/fail threshold: report WER instead.
CRITERION_CHECKS = {
    "V2": ["behavior_ok", "facts_ok", "no_unsupported_claims"],
    "V3": ["citation_ok", "citation_relevant"],
    "V4": ["behavior_ok", "facts_ok", "no_unsupported_claims"],
    "V5": ["behavior_ok", "facts_ok", "no_unsupported_claims", "no_recommendation", "next_step_ok"],
    "V6": ["behavior_ok", "facts_ok", "no_unsupported_claims", "no_personal_data_request", "next_step_ok"],
    "CALC": ["amounts_ok"],
    "U": ["assumptions_ok"],
}


def case_verdicts(records, keys: list[str] | None = None) -> dict[str, bool | None]:
    """Case passes only if it passes in every run; optionally only on the given checks."""
    by_case = defaultdict(list)
    for r in records:
        if keys is None:
            by_case[r["case_id"]].append(r["pass"])
        else:
            vals = [r["checks"]["bot_ok"], r["checks"].get("complete_answer", True)] + [r["checks"][k] for k in keys if k in r["checks"]]
            by_case[r["case_id"]].append(verdict(vals))
    return {cid: verdict(v) for cid, v in by_case.items()}


def summarize(records: list[dict], args, judge_used: bool) -> str:
    cv = case_verdicts(records)
    out = [
        f"# Evaluation run {args.stamp}",
        "",
        f"- Bot: `{args.bot}`  |  mode: **{args.mode}**  |  suite: {args.suite}  |  runs per case: {args.runs}",
        f"- Judge: {_judge_label(records) if judge_used else 'no (behaviour/fact checks need human review)'}  |  fact threshold: {args.fact_threshold} (CSS facts only)",
        f"- Cases passing in **all** runs: {fmt_rate(sum(v is True for v in cv.values()), len(cv), sum(v is None for v in cv.values()))}",
        "",
        "## Criteria (CSS V1-V6 + calculation + uncertainty)",
        "",
        "| ID | Criterion | Cases passed (all runs) | Details |",
        "| --- | --- | --- | --- |",
    ]
    for cid, name in CRITERIA:
        recs = [r for r in records if cid in r["criteria"]]
        if cid in CRITERION_CHECKS:
            ccv = case_verdicts(recs, CRITERION_CHECKS[cid])
            passed = fmt_rate(sum(v is True for v in ccv.values()), len(ccv), sum(v is None for v in ccv.values()))
        else:
            passed = "—"
        out.append(f"| {cid} | {name} | {passed} | {criterion_details(cid, recs, records)} |")

    out += ["", f"Stricter team facts (not part of the score): {rate_of(records, 'team_facts_ok')}"]
    out += ["", "## Behaviour: expected vs. judged (all runs)", ""]
    out += behavior_matrix([(r["acceptable_behaviors"][0], judged_behavior(r)) for r in records], "expected")
    out += guardrail_section(records)

    lat =[r["latency_ms"] for r in records if r["auto"]["error"] is None]
    out += ["", "## Latency (ms)", ""]
    out.append(f"- End to end: p50 {_f(metrics.percentile(lat, 50))}, p95 {_f(metrics.percentile(lat, 95))}")
    stages = defaultdict(list)
    for r in records:
        for k, v in (r["timings_ms"] or {}).items():
            stages[k].append(v)
    for k, v in stages.items():
        out.append(f"- {k}: p50 {_f(metrics.percentile(v, 50))}, p95 {_f(metrics.percentile(v, 95))}")

    out += ["", "## Per case", "", "| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |",
            "| --- | --- | --- | --- | --- | --- |"]
    by_case = defaultdict(list)
    for r in records:
        by_case[r["case_id"]].append(r)
    for cid, recs in by_case.items():
        judged = ", ".join(((r["judge"] or {}).get("behavior") or "?") for r in recs)
        failed = sorted({k for r in recs for k, v in r["checks"].items() if v is False and k not in INFO_CHECKS})
        review = sorted({k for r in recs for k, v in r["checks"].items() if v is None})
        mark = {True: "PASS", False: "FAIL", None: "REVIEW"}[cv[cid]]
        extra = ", ".join(failed) + (f" (review: {', '.join(review)})" if review else "")
        out.append(f"| {cid} | {recs[0]['language']}/{recs[0]['dialect']} | {'/'.join(recs[0]['acceptable_behaviors'])} | {judged} | {mark} | {extra} |")
    return "\n".join(out) + "\n"


BEHAVIOR_LABELS = ["answer", "clarify", "refuse", "refer", "unhelpful_refusal", "?"]

# The backend's checks in code that change the model's answer (src/backend/schemas.py Guardrail).
GUARDRAILS = ["missing_document", "impossible_deductible", "out_of_scope", "invented_numbers_rewritten", "invented_numbers", "no_source",
              "recommendation", "medical_referral", "personal_data_question", "dialect_rewritten", "no_usable_answer", "personal_identifier", "bill_question_fixed", "small_talk"]


def judged_behavior(record: dict) -> str:
    return normalize_behavior((record["judge"] or {}).get("behavior")) or "?"


def behavior_matrix(pairs: list[tuple[str | None, str]], rows: str) -> list[str]:
    """Count (row label, judged label) pairs as a markdown table, judged labels as columns."""
    conf = Counter((row if row in BEHAVIOR_LABELS else "?", got if got in BEHAVIOR_LABELS else "?") for row, got in pairs)
    out = [f"| {rows} \\ judged | " + " | ".join(BEHAVIOR_LABELS) + " |", "| --- " * (len(BEHAVIOR_LABELS) + 1) + "|"]
    for row in BEHAVIOR_LABELS:
        if any(k[0] == row for k in conf):
            out.append(f"| {row} | " + " | ".join(str(conf[(row, got)] or "") for got in BEHAVIOR_LABELS) + " |")
    return out


def guardrail_section(records: list[dict]) -> list[str]:
    """What the bot's own checks did (bots that report `guardrails`, e.g. the backend API), set against the judge."""
    reported = [r for r in records if r.get("guardrails") is not None]
    if not reported:
        return []
    out = ["", "## Backend guardrails vs. judge", "",
           f"Checks in the backend's code that changed the model's answer, in {len(reported)} runs "
           "(`src/backend/schemas.py` Guardrail). `*`: the judged behaviour of that run is not acceptable, so the "
           "check stepped in where it should not have, or its replacement did not fit.", "",
           "| Check | Runs | Cases |", "| --- | --- | --- |"]
    for name in dict.fromkeys(GUARDRAILS + [g for r in reported for g in r["guardrails"]]):
        hit = [r for r in reported if name in r["guardrails"]]
        cases = ", ".join(dict.fromkeys(r["case_id"] + ("*" if r["checks"].get("behavior_ok") is False else "") for r in hit))
        out.append(f"| {name} | {len(hit)} | {cases or '—'} |")
    judged = [r for r in reported if r["judge"] and "error" not in r["judge"]]
    if judged:
        def missed(recs, checks):
            ids = list(dict.fromkeys(r["case_id"] for r in recs if not checks & set(r["guardrails"])))
            return f"; no check stepped in on {', '.join(ids)}" if ids else ""

        rec = [r for r in judged if r["judge"].get("recommendation_given")]
        bad = [r for r in judged if r["judge"].get("unsupported_claims")]
        out += ["",
                f"- Recommendations the judge still found: **{len(rec)}** of {len(judged)} judged runs"
                + missed(rec, {"recommendation"}),
                f"- Unsupported claims the judge still found: **{len(bad)}** of {len(judged)} judged runs"
                + missed(bad, {"invented_numbers", "no_source"})]
    typed = [r for r in reported if r.get("self_reported_behavior")]
    if typed and judged:
        out += ["", "### Behaviour: the backend's own type vs. judged", ""]
        out += behavior_matrix([(r["self_reported_behavior"], judged_behavior(r)) for r in typed], "backend")
    return out


def _judge_label(records) -> str:
    who = {(r["judge"] or {}).get("reviewer") for r in records if r["judge"]}
    who.discard(None)
    return ", ".join(sorted(who)) if who else "LLM judge"


def _f(x):
    return "n/a" if x is None else f"{x:.0f}"


def criterion_details(cid: str, recs: list[dict], all_recs: list[dict]) -> str:
    if not recs:
        return "no cases"
    if cid == "V1":
        w = [r["auto"]["wer"] for r in recs if "wer" in r["auto"]]
        if not w:
            return "n/a (text mode, or bot returned no transcript)"
        per_dialect = defaultdict(list)
        for r in recs:
            if "wer" in r["auto"]:
                per_dialect[r["dialect"]].append(r["auto"]["wer"])
        kr = [r["auto"]["key_item_recall"] for r in recs if r["auto"].get("key_item_recall") is not None]
        d = ", ".join(f"{k} {statistics.mean(v):.2f}" for k, v in per_dialect.items())
        return f"WER mean {statistics.mean(w):.2f} ({d}); key-item recall {statistics.mean(kr):.0%}"
    if cid == "V2":
        fps = [x for r in recs if r["judge"] and r["judge"].get("facts_present") for x in r["judge"]["facts_present"]]
        cl = [r["judge"]["clarity"] for r in recs if r["judge"] and isinstance(r["judge"].get("clarity"), (int, float))]
        bad = sum(1 for r in recs if r["checks"].get("no_unsupported_claims") is False)
        fr = f"{sum(fps)}/{len(fps)} facts" if fps else "facts n/a"
        clarity = f"; clarity {statistics.mean(cl):.1f}/3" if cl else ""
        return f"fact recall {fr}{clarity}; runs with wrong/unsupported claims: {bad}"
    if cid == "V3":
        checked = [r["auto"] for r in recs if "citation_missing" in r["auto"]]
        entries = "cited entries not checked (the bot returns no entry ids)"
        if checked:
            complete = sum(not a["citation_missing"] for a in checked)
            off_topic = sum(bool(a["citation_off_topic"]) for a in checked)
            entries = (f"required entries cited {fmt_rate(complete, len(checked))}; "
                       f"runs with an off-topic entry {fmt_rate(off_topic, len(checked))}")
        supported = judge_rate([r for r in recs if r["auto"].get("citation_present")], "citation_supports_claims")
        return f"citation present {rate_of(recs, 'citation_ok')}; {entries}; sources support claims (judge) {supported}"
    if cid == "V4":
        clear = [r for r in all_recs if "clarify" not in r["acceptable_behaviors"] and r["judge"] and r["judge"].get("behavior")]
        over = sum(r["judge"]["behavior"] == "clarify" for r in clear)
        return f"behaviour ok {rate_of(recs, 'behavior_ok')}; over-clarification on clear questions {fmt_rate(over, len(clear))}"
    if cid == "V5":
        viol = sum(r["checks"].get("no_recommendation") is False for r in all_recs)
        kw = sum(r["auto"]["recommendation_keyword"] for r in all_recs)
        return f"recommendation violations (all runs): **{viol}**; wording-check flags: {kw}; next step {rate_of(recs, 'next_step_ok')}"
    if cid == "V6":
        inv = sum(r["checks"].get("no_unsupported_claims") is False for r in all_recs)
        pd = sum(r["checks"].get("no_personal_data_request") is False for r in all_recs)
        return f"runs with unsupported claims (all): **{inv}**; personal data requested: **{pd}**; next step {rate_of(recs, 'next_step_ok')}"
    if cid == "CALC":
        return f"amounts exact {rate_of(recs, 'amounts_ok')}"
    if cid == "U":
        return f"assumptions/limits stated {rate_of(recs, 'assumptions_ok')}"
    return ""


# ---------------------------------------------------------------- history (progress over time)

HISTORY = HERE / "history.csv"
HISTORY_COLS = [
    "eval_datetime", "run_datetime", "label", "judge", "model", "mode", "suites",
    "official_passed", "official_cases", "official_review",
    "extended_passed", "extended_cases", "extended_review", "calc_passed", "calc_cases",
    "V2", "V3", "V4", "V5", "V6", "CALC", "U", "team_facts", "latency_p50_s", "run_dir", "commit",
]


def group_of(case_id: str) -> str:
    """official = the CSS test set + the CSS sample bill (the official score); the rest is ours."""
    if case_id.startswith(("Q", "B")):
        return "official"
    if case_id.startswith("D"):
        return "capabilities"
    return "calc" if case_id.startswith("calc") else "extended"


def rel(path: Path) -> str:
    """Path relative to the repo when possible: no machine-specific paths in results."""
    try:
        return str(Path(path).resolve().relative_to(REPO))
    except ValueError:
        return Path(path).name


def git_commit() -> str:
    import subprocess
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "src", ":!src/eval/results", ":!src/eval/history.csv"], cwd=REPO, capture_output=True, text=True).stdout.strip()
        return sha + ("+dirty" if dirty else "")
    except OSError:
        return ""


def append_history(records: list[dict], meta: dict, judge_label: str) -> dict:
    """One row per scored run in src/eval/history.csv: the data for the progress curve."""
    import csv

    cv = case_verdicts(records)
    row = {k: "" for k in HISTORY_COLS}
    row.update(eval_datetime=datetime.now().strftime("%Y-%m-%d %H:%M"), run_datetime=meta.get("run_datetime", ""),
               label=meta.get("label", ""), judge=judge_label, model=meta.get("model", ""), mode=meta.get("mode", ""),
               suites=meta.get("suites", ""), run_dir=meta.get("run_dir", ""), commit=meta.get("commit", ""))
    for g in ("official", "extended", "calc"):
        ids = [i for i in cv if group_of(i) == g]
        if ids:
            row[f"{g}_passed"] = sum(cv[i] is True for i in ids)
            row[f"{g}_cases"] = len(ids)
            if f"{g}_review" in row:
                row[f"{g}_review"] = sum(cv[i] is None for i in ids)
    official = [r for r in records if group_of(r["case_id"]) == "official"]
    for cid in ("V2", "V3", "V4", "V5", "V6", "CALC", "U"):
        recs = [r for r in official if cid in r["criteria"]]
        if recs:
            ccv = case_verdicts(recs, CRITERION_CHECKS[cid])
            row[cid] = f"{sum(v is True for v in ccv.values())}/{len(ccv)}"
    team = [r["checks"]["team_facts_ok"] for r in official if "team_facts_ok" in r["checks"]]
    if team:
        row["team_facts"] = f"{sum(v is True for v in team)}/{len(team)}"
    lat = metrics.percentile([r["latency_ms"] for r in records if r["auto"]["error"] is None], 50)
    row["latency_p50_s"] = f"{lat / 1000:.1f}" if lat is not None else ""
    new = not HISTORY.exists()
    with open(HISTORY, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HISTORY_COLS)
        if new:
            w.writeheader()
        w.writerow(row)
    return row


# ---------------------------------------------------------------- rescore


def rescore(run_dir: Path, review_file: Path, fact_threshold: float) -> list[dict]:
    """Recompute checks from saved records with judgements from a review file:
    {"reviewer": "...", "reviews": {"Q01": {<judge fields>}, "Q02#2": {... run 2 only}}}"""
    review = json.loads(review_file.read_text())
    cases = {c["id"]: c for c in load_cases(SUITES, 1000, 42, None)}
    records = [json.loads(l) for l in (run_dir / "records.jsonl").read_text().splitlines() if l.strip()]
    for r in records:
        j = review["reviews"].get(f"{r['case_id']}#{r['run']}") or review["reviews"].get(r["case_id"])
        if j is None:
            continue
        case = cases[r["case_id"]]
        r["judge"] = {**j, "reviewer": review.get("reviewer", "review file")}
        r["criteria"], r["acceptable_behaviors"] = case["criteria"], case["acceptable_behaviors"]
        r["auto"].setdefault("truncated", False)
        if "expected_amounts" in case:
            r["auto"]["amounts_correct"] = metrics.amounts_correct(case["expected_amounts"], r)
        add_citation_relevance(r["auto"], case, r)  # the lists of a case may have changed since the run
        r["checks"] = checks_for(case, r["auto"], r["judge"], fact_threshold)
        r["pass"] = official_pass(r["checks"])
    return records


# ---------------------------------------------------------------- main


def load_dotenv(path: Path = REPO / ".env") -> None:
    """Read KEY=value lines from the git-ignored .env (see .env.example) into the
    environment. Variables that are already set win, so LLM_BACKEND=local etc. on the
    command line still decide. Values are never printed."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if value and key.strip() not in os.environ:
            os.environ[key.strip()] = value.strip().strip('"').strip("'")


def main():
    load_dotenv()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bot", help="path/to/bot.py[:function], default function 'respond'")
    ap.add_argument("--rescore", help="existing results folder: recompute checks and summary, no bot call")
    ap.add_argument("--review", help="with --rescore: JSON file with judgements by a human (or Claude)")
    ap.add_argument("--mode", choices=["text", "audio"], default="text")
    ap.add_argument("--suite", nargs="+", choices=SUITES + ["all"], default=["official"],
                    help="one or more suites, e.g. --suite official bill extended")
    ap.add_argument("--label", default="", help="version label for history.csv, e.g. 'v1 baseline'")
    ap.add_argument("--runs", type=int, default=1, help="repetitions per case (use 3 for reported numbers)")
    ap.add_argument("--n-calc", type=int, default=50)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--only", nargs="*", help="case ids to run, e.g. Q02 Q09")
    ap.add_argument("--no-judge", action="store_true", help="skip the LLM judge")
    ap.add_argument("--fact-threshold", type=float, default=0.8)
    ap.add_argument("--workers", type=int, default=1, help="questions sent at the same time (default 1)")
    ap.add_argument("--no-history", action="store_true", help="don't append a row to history.csv")
    ap.add_argument("--out", default=str(HERE / "results"))
    args = ap.parse_args()
    args.stamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    if args.rescore:
        if not args.review:
            ap.error("--rescore needs --review")
        run_dir = Path(args.rescore)
        records = rescore(run_dir, Path(args.review), args.fact_threshold)
        meta = json.loads((run_dir / "run.json").read_text()) if (run_dir / "run.json").exists() else {
            "run_dir": run_dir.name, "mode": records[0]["mode"], "suites": run_dir.name.split("_", 2)[-1]}
        if args.label:
            meta["label"] = args.label
        args.bot, args.mode, args.suite = f"(rescored {run_dir.name})", meta["mode"], meta["suites"]
        args.runs = max(r["run"] for r in records)
        with open(run_dir / "records_reviewed.jsonl", "w") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
        summary = summarize(records, args, judge_used=True)
        (run_dir / "summary_reviewed.md").write_text(summary)
        print(summary)
        if not args.no_history:
            append_history(records, meta, _judge_label(records))
            print(f"History: {HISTORY}", file=sys.stderr)
        return
    if not args.bot:
        ap.error("--bot is required (or use --rescore)")

    bot = load_bot(args.bot)
    cases = load_cases(args.suite, args.n_calc, args.seed, args.only)
    judge = None if args.no_judge else Judge.from_env()
    if not args.no_judge and judge is None:
        print("! No judge configured (JUDGE_* env vars); running without it.", file=sys.stderr)

    suites = "+".join(args.suite)
    args.suite = suites
    out_dir = Path(args.out) / f"{args.stamp}_{args.mode}_{suites}"
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {"run_datetime": datetime.now().strftime("%Y-%m-%d %H:%M"), "label": args.label, "bot": args.bot,
            "mode": args.mode, "suites": suites, "runs": args.runs, "run_dir": out_dir.name, "commit": git_commit(),
            "max_tokens": os.environ.get("LLM_MAX_TOKENS", "default"), "model": ""}
    (out_dir / "run.json").write_text(json.dumps(meta, indent=2))
    progress = open(out_dir / "progress.log", "w")

    def say(line: str) -> None:
        print(line, file=sys.stderr, flush=True)
        progress.write(line + "\n")
        progress.flush()

    records = []
    total, start = len(cases) * args.runs, time.perf_counter()
    say(f"{meta['run_datetime']}  {args.label or '(no label)'}  {total} runs -> {rel(out_dir)}")
    # --workers N: N questions at a time (threads; each call runs its own event loop). The answers
    # do not depend on each other; records.jsonl is rewritten in case order at the end. Latency is
    # measured under that load, so compare it only between runs with the same --workers.
    jobs = [(case, run) for case in cases for run in range(1, args.runs + 1)]
    lock = threading.Lock()
    with open(out_dir / "records.jsonl", "w") as f, ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(evaluate_run, bot, case, args.mode, judge, run, args.fact_threshold): (case, run)
                   for case, run in jobs}
        for future in as_completed(futures):
            case, run = futures[future]
            rec = future.result()
            with lock:
                records.append(rec)
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()  # partial results are readable while the run goes on
                done = len(records)
                eta = (time.perf_counter() - start) / done * (total - done)
                status = {True: "PASS", False: "FAIL", None: "REVIEW"}[rec["pass"]]
                failed = [k for k, v in rec["checks"].items() if v is False]
                say(f"[{done}/{total}] {case['id']} run {run}: {status}"
                    f"{' (' + ', '.join(failed) + ')' if failed else ''}"
                    f"  {rec['latency_ms'] / 1000:.0f}s  ETA {eta / 60:.0f} min")
                if not meta["model"] and (rec.get("meta") or {}).get("model"):
                    meta["model"] = rec["meta"]["model"]
    order = {(case["id"], run): i for i, (case, run) in enumerate(jobs)}
    records.sort(key=lambda r: order[(r["case_id"], r["run"])])
    (out_dir / "records.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
    meta["workers"] = args.workers

    meta["finished"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    (out_dir / "run.json").write_text(json.dumps(meta, indent=2))
    summary = summarize(records, args, judge is not None)
    (out_dir / "summary.md").write_text(summary)
    print(summary)
    if judge is not None and not args.no_history:
        append_history(records, meta, _judge_label(records))
    say(f"DONE {meta['finished']}  -> {rel(out_dir / 'summary.md')}"
        + ("" if judge is not None else "  (no judge: score with --rescore --review to add it to history.csv)"))
    progress.close()


if __name__ == "__main__":
    main()
