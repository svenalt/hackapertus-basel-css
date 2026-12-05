"""Tests for scripts/interaction_report.py.

Run from the repo root: uv run --no-project --with pytest pytest scripts/tests
"""

import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "interaction_report.py"
spec = importlib.util.spec_from_file_location("interaction_report", SCRIPT)
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)

OLD = {"prompts": "aaa", "knowledge_base": "k1", "model": "apertus-70b", "model_small": None, "backend": None, "app": None}
NEW = {**OLD, "prompts": "bbb"}


def turn(turn_id, time, version=OLD, type="answer", topic="kostenbeteiligung", guardrails=(), sources=("franchise",), language="de"):
    return {
        "event": "turn",
        "time": time,
        "turn_id": turn_id,
        "type": type,
        "topic": topic,
        "guardrails": list(guardrails),
        "sources": list(sources),
        "language": language,
        "version": version,
    }


def rating(turn_id, value, reason=None, comment=None, time="2026-12-05T10:00:00+00:00"):
    return {"event": "feedback", "time": time, "turn_id": turn_id, "rating": value, "reason": reason, "comment": comment}


EVENTS = [
    turn("a", "2026-12-05T09:00:00+00:00"),
    turn("b", "2026-12-05T09:01:00+00:00", sources=("franchise", "selbstbehalt")),
    turn("c", "2026-12-05T09:02:00+00:00", type="refer", topic="leistungsumfang", guardrails=["out_of_scope"], sources=["css-kontakt"]),
    turn("d", "2026-12-05T09:03:00+00:00", type="refer", topic="leistungsumfang", guardrails=["out_of_scope"], sources=["css-kontakt"]),
    turn("e", "2026-12-05T09:04:00+00:00", type="refer", topic=None, guardrails=["invented_numbers_rewritten", "no_source"], sources=[]),
    turn("f", "2026-12-06T09:00:00+00:00", version=NEW, language="fr"),
    rating("a", "up"),
    rating("b", "up"),
    rating("b", "down", "wrong", "Der Betrag stimmt nicht."),  # the person changed the rating
    rating("c", "down", "no_answer"),
    rating("f", "up"),
    rating("gone", "down"),
]


def test_answers_and_ratings_per_version():
    summary = report.summarize(EVENTS)
    old, new = summary["versions"]
    assert (old["version"], new["version"]) == (OLD, NEW)
    assert (old["answers"], old["first"], old["last"]) == (5, "2026-12-05T09:00:00+00:00", "2026-12-05T09:04:00+00:00")
    assert old["types"] == {"refer": 3, "answer": 2}
    assert old["guardrails"] == {"out_of_scope": 2, "invented_numbers_rewritten": 1, "no_source": 1}
    assert (old["rated"], old["up"], old["down"]) == (3, 1, 2)
    assert (new["answers"], new["rated"], new["up"], new["down"]) == (1, 1, 1, 0)
    assert summary["ratings_without_answer"] == 1


def test_knowledge_gaps_are_the_topics_nothing_was_found_for():
    old = report.summarize(EVENTS)["versions"][0]
    assert old["gaps"] == {"leistungsumfang": 2, "unknown": 1}


def test_ratings_by_topic_source_reason_and_language():
    old, new = report.summarize(EVENTS)["versions"]
    assert old["by_topic"] == {
        "kostenbeteiligung": {"rated": 2, "down": 1},
        "leistungsumfang": {"rated": 1, "down": 1},
    }
    # An answer counts for every entry it cites.
    assert old["by_source"] == {
        "franchise": {"rated": 2, "down": 1},
        "css-kontakt": {"rated": 1, "down": 1},
        "selbstbehalt": {"rated": 1, "down": 1},
    }
    assert old["by_type"] == {"answer": {"rated": 2, "down": 1}, "refer": {"rated": 1, "down": 1}}
    assert old["reasons"] == {"wrong": 1, "no_answer": 1}
    assert old["comments"] == [{"rating": "down", "reason": "wrong", "comment": "Der Betrag stimmt nicht."}]
    assert new["by_language"] == {"fr": {"rated": 1, "down": 0}}


def write(folder: Path, events: list[dict], extra: str = "") -> Path:
    folder.mkdir(exist_ok=True)
    (folder / "2026-12-05.jsonl").write_text("".join(json.dumps(event) + "\n" for event in events) + extra, encoding="utf-8")
    return folder


def test_reads_a_folder_and_skips_unreadable_lines(tmp_path):
    folder = write(tmp_path / "interactions", EVENTS[:2], extra='not json\n\n{"event": "other"}\n')
    events, unreadable = report.load([folder])
    assert ([event["turn_id"] for event in events], unreadable) == (["a", "b"], 2)
    assert report.load([folder / "2026-12-05.jsonl"]) == (events, unreadable)


def shared(turn_id, question, answer, value="down", reason="wrong", time="2026-12-05T11:00:00+00:00"):
    """A rating the person sent with the question and the answer, as the API keeps them."""
    kept = {"question": question, "question_removed": {}, "answer": answer, "answer_removed": {}}
    return {**rating(turn_id, value, reason, time=time), "shared": kept}


def test_shared_questions_and_answers_are_listed_for_reading(capsys, tmp_path):
    events = EVENTS + [
        shared("c", "Zahlt die Grundversicherung die Brille von [PERSON]?", "Dazu habe ich keine Informationen."),
        shared("d", None, None),  # the person agreed, but the text could not be anonymized
        # Shared first, then rated again without sharing: the later rating counts.
        shared("a", "Was ist eine Franchise?", "Ein Jahresbetrag.", time="2026-12-05T11:00:00+00:00"),
        rating("a", "up", time="2026-12-05T12:00:00+00:00"),
    ]
    first = report.summarize(events)["versions"][0]
    assert first["shared"] == [
        {
            "rating": "down",
            "reason": "wrong",
            "topic": "leistungsumfang",
            "type": "refer",
            "question": "Zahlt die Grundversicherung die Brille von [PERSON]?",
            "answer": "Dazu habe ich keine Informationen.",
        }
    ]
    assert report.summarize(EVENTS)["versions"][0]["shared"] == []

    folder = write(tmp_path / "interactions", events)
    assert report.main([str(folder)]) == 0
    printed = capsys.readouterr().out
    assert "**Shared questions and answers**" in printed
    assert "- down, wrong (leistungsumfang, refer)" in printed
    assert "  - Question: Zahlt die Grundversicherung die Brille von [PERSON]?" in printed
    assert "  - Answer: Dazu habe ich keine Informationen." in printed
    assert "Was ist eine Franchise?" not in printed


def test_markdown_report(tmp_path, capsys):
    folder = write(tmp_path / "interactions", EVENTS)
    assert report.main([str(folder)]) == 0
    printed = capsys.readouterr().out
    assert "## Version 1" in printed and "## Version 2" in printed
    assert "prompts `aaa`, knowledge_base `k1`, model `apertus-70b`" in printed
    assert "| leistungsumfang | 2 (40 %) |" in printed
    assert "3 of 5 answers rated, 2 (67 %) of them down." in printed
    assert "| franchise | 2 | 1 (50 %) |" in printed
    assert "- down, wrong: Der Betrag stimmt nicht." in printed
    assert "1 ratings name an answer that is not in these files." in printed


def test_json_report(tmp_path, capsys):
    folder = write(tmp_path / "interactions", EVENTS, extra="not json\n")
    assert report.main([str(folder), "--json"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["unreadable_lines"] == 1
    assert [version["answers"] for version in printed["versions"]] == [5, 1]


def test_no_records_and_missing_folder(tmp_path, capsys):
    (tmp_path / "empty").mkdir()
    assert report.main([str(tmp_path / "empty")]) == 0
    assert "No answers recorded." in capsys.readouterr().out
    assert report.main([str(tmp_path / "missing")]) == 2
    assert "not found" in capsys.readouterr().err
