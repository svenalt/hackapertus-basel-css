"""Where the voicebot fails, from its interaction records (src/backend/interactions.py).

Reads the JSON Lines files the API writes with INTERACTION_LOG_DIR set and prints, per
version of prompts, knowledge base and models: how the answers divide into types, how
often each check in code stepped in, which topics were handed over because the knowledge
base does not cover them, and how people rated the answers, by topic, cited source,
reason and language. The only text of a conversation in the records is a question and
its answer that a person agreed to share with a rating, with personal data taken out by
the API. The report lists these, to be read by a person before a test case or a
knowledge base entry is written from them.

Run from the repo root, with the folder or the files:

    python3 scripts/interaction_report.py path/to/interactions
    python3 scripts/interaction_report.py path/to/interactions --json

A rating counts for the version of the answer it rates. If a person rates an answer
twice, the later rating counts, also for what was shared with it.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

# The checks that mean the knowledge base had nothing for the question (schemas.Guardrail).
GAP_GUARDRAILS = {"out_of_scope", "no_source"}
VERSION_FIELDS = ("prompts", "knowledge_base", "model", "model_small", "backend", "app")


def load(paths: list[Path]) -> tuple[list[dict], int]:
    """The records of the files, or of the .jsonl files of a folder, and the number of unreadable lines."""
    files = [file for path in paths for file in (sorted(path.glob("*.jsonl")) if path.is_dir() else [path])]
    events, unreadable = [], 0
    for file in files:
        for line in file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                unreadable += 1
                continue
            if isinstance(event, dict) and event.get("event") in ("turn", "feedback"):
                events.append(event)
            else:
                unreadable += 1
    return events, unreadable


def _rated(turns: list[dict], ratings: dict[str, dict], keys) -> dict[str, dict[str, int]]:
    """Rated answers and those rated down, per value keys(turn, rating) gives for an answer."""
    table: dict[str, dict[str, int]] = defaultdict(lambda: {"rated": 0, "down": 0})
    for turn in turns:
        rating = ratings.get(turn["turn_id"])
        if not rating:
            continue
        for key in keys(turn, rating):
            table[key]["rated"] += 1
            table[key]["down"] += rating["rating"] == "down"
    return dict(sorted(table.items(), key=lambda item: (-item[1]["down"], -item[1]["rated"], item[0])))


def summarize(events: list[dict]) -> dict:
    turns = [event for event in events if event["event"] == "turn"]
    ratings = {event["turn_id"]: event for event in events if event["event"] == "feedback"}  # the later one wins
    known = {turn["turn_id"] for turn in turns}

    by_version: dict[tuple, list[dict]] = defaultdict(list)
    for turn in turns:
        version = turn.get("version") or {}
        by_version[tuple(version.get(field) for field in VERSION_FIELDS)].append(turn)

    versions = []
    for key, answers in by_version.items():
        rated = [ratings[turn["turn_id"]] for turn in answers if turn["turn_id"] in ratings]
        gaps = [turn for turn in answers if GAP_GUARDRAILS & set(turn.get("guardrails") or [])]
        versions.append(
            {
                "version": dict(zip(VERSION_FIELDS, key)),
                "first": min(turn["time"] for turn in answers),
                "last": max(turn["time"] for turn in answers),
                "answers": len(answers),
                "types": dict(Counter(turn["type"] for turn in answers).most_common()),
                "guardrails": dict(Counter(name for turn in answers for name in turn.get("guardrails") or []).most_common()),
                "gaps": dict(Counter(turn.get("topic") or "unknown" for turn in gaps).most_common()),
                "rated": len(rated),
                "up": sum(rating["rating"] == "up" for rating in rated),
                "down": sum(rating["rating"] == "down" for rating in rated),
                "by_topic": _rated(answers, ratings, lambda turn, _: [turn.get("topic") or "unknown"]),
                "by_source": _rated(answers, ratings, lambda turn, _: turn.get("sources") or ["no source"]),
                "by_type": _rated(answers, ratings, lambda turn, _: [turn["type"]]),
                "by_language": _rated(answers, ratings, lambda turn, _: [turn.get("language") or "unknown"]),
                "reasons": dict(Counter(r.get("reason") or "none given" for r in rated if r["rating"] == "down").most_common()),
                "comments": [
                    {"rating": r["rating"], "reason": r.get("reason"), "comment": r["comment"]} for r in rated if r.get("comment")
                ],
                "shared": [
                    {
                        "rating": ratings[turn["turn_id"]]["rating"],
                        "reason": ratings[turn["turn_id"]].get("reason"),
                        "topic": turn.get("topic"),
                        "type": turn["type"],
                        "question": shared.get("question"),
                        "answer": shared.get("answer"),
                    }
                    for turn in answers
                    # Without a text (anonymization failed) there is nothing to read.
                    if (shared := (ratings.get(turn["turn_id"]) or {}).get("shared"))
                    and (shared.get("question") or shared.get("answer"))
                ],
            }
        )
    versions.sort(key=lambda version: version["first"])
    return {"versions": versions, "ratings_without_answer": sum(turn_id not in known for turn_id in ratings)}


def _share(part: int, whole: int) -> str:
    return f"{part} ({100 * part / whole:.0f} %)" if whole else "0"


def _counts(title: str, counts: dict[str, int], whole: int, empty: str) -> list[str]:
    if not counts:
        return [f"**{title}:** {empty}", ""]
    return [f"**{title}**", "", "| | Answers |", "| --- | --- |", *(f"| {name} | {_share(n, whole)} |" for name, n in counts.items()), ""]


def _ratings(title: str, table: dict[str, dict[str, int]]) -> list[str]:
    rows = [f"| {name} | {row['rated']} | {_share(row['down'], row['rated'])} |" for name, row in table.items()]
    return [f"**{title}**", "", "| | Rated | Rated down |", "| --- | --- | --- |", *rows, ""]


def markdown(summary: dict, unreadable: int = 0) -> str:
    out = ["# Interaction report", ""]
    if not summary["versions"]:
        out += ["No answers recorded.", ""]
    for number, version in enumerate(summary["versions"], 1):
        names = ", ".join(f"{field} `{value}`" for field, value in version["version"].items() if value)
        out += [f"## Version {number}", "", f"{names or 'no version recorded'}", ""]
        out += [f"{version['answers']} answers from {version['first']} to {version['last']}.", ""]
        out += _counts("Answer types", version["types"], version["answers"], "none")
        out += _counts("Checks in code that stepped in", version["guardrails"], version["answers"], "none stepped in")
        out += _counts(
            "Knowledge gaps: topics of the questions the knowledge base had nothing for",
            version["gaps"],
            version["answers"],
            "none",
        )
        if not version["rated"]:
            out += ["**Ratings:** none", ""]
            continue
        out += [
            f"**Ratings:** {version['rated']} of {version['answers']} answers rated, "
            f"{_share(version['down'], version['rated'])} of them down.",
            "",
        ]
        out += _ratings("By topic", version["by_topic"])
        out += _ratings("By cited source", version["by_source"])
        out += _ratings("By answer type", version["by_type"])
        out += _ratings("By language", version["by_language"])
        out += _counts("Reasons for a rating down", version["reasons"], version["down"], "none")
        if version["comments"]:
            out += ["**Comments**", ""]
            out += [f"- {c['rating']}, {c['reason'] or 'no reason'}: {c['comment']}" for c in version["comments"]]
            out += [""]
        if version["shared"]:
            out += ["**Shared questions and answers** (personal data taken out; read by a person before use)", ""]
            for shared in version["shared"]:
                where = f"{shared['topic'] or 'unknown'}, {shared['type']}"
                out += [
                    f"- {shared['rating']}, {shared['reason'] or 'no reason'} ({where})",
                    f"  - Question: {shared['question'] or 'not kept'}",
                    f"  - Answer: {shared['answer'] or 'not kept'}",
                ]
            out += [""]
    if summary["ratings_without_answer"]:
        out += [f"{summary['ratings_without_answer']} ratings name an answer that is not in these files.", ""]
    if unreadable:
        out += [f"{unreadable} lines could not be read and were left out.", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("paths", nargs="+", type=Path, help="folder with .jsonl files (INTERACTION_LOG_DIR), or the files")
    parser.add_argument("--json", action="store_true", help="the numbers as JSON instead of Markdown")
    args = parser.parse_args(argv)
    missing = [str(path) for path in args.paths if not path.exists()]
    if missing:
        print(f"not found: {', '.join(missing)}", file=sys.stderr)
        return 2
    events, unreadable = load(args.paths)
    summary = summarize(events)
    if args.json:
        print(json.dumps({**summary, "unreadable_lines": unreadable}, ensure_ascii=False, indent=2))
    else:
        print(markdown(summary, unreadable))
    return 0


if __name__ == "__main__":
    sys.exit(main())
