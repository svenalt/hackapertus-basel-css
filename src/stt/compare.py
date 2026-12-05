"""Compare transcripts: Whisper (local and Hugging Face) vs. Apertus v1.5 audio input (gateway).

Runs every data/*.wav through each system, scores it against the customer
question in data/data_description.md and writes
docs/stt_comparison.md plus docs/stt_comparison.json.

Run from src/stt (finished results are cached, rerunning only fills gaps):
    uv run compare.py                      # all systems
    uv run compare.py --only whisper       # or: --only apertus, --only HF
    uv run compare.py --redo apertus       # discard cached results of a system
    uv run compare.py --only CSCS --runs 3 # repeat each file, as the main evaluation does

Besides the WER, the report counts the key items of each case (amounts, Franchise,
Selbstbehalt...) from src/eval/test_cases.json that survive in the transcript: the
words the voicebot needs to answer, whatever the wording around them.

The reference is the scripted Standard German / French question, not a verbatim
transcript of what the speaker said in dialect, so the word error rate (WER)
also counts legitimate rewordings. Read the transcripts, not only the number.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

from dotenv import load_dotenv

REPO = Path(__file__).resolve().parents[2]
load_dotenv(REPO / ".env")

sys.path.insert(0, str(REPO / "src" / "eval"))
import metrics  # noqa: E402  (key-item recall, shared with the main evaluation)

import apertus_stt  # noqa: E402  (reads LLM_* from the environment loaded above)
import hf_stt  # noqa: E402  (reads HF_TOKEN)
import mlx_stt  # noqa: E402  (transcribing needs the mlx extra on Apple Silicon)
import stt_prompts  # noqa: E402
import whisper_stt  # noqa: E402

DATA = REPO / "data"
REPORT = REPO / "docs" / "stt_comparison.md"
RESULTS = REPO / "docs" / "stt_comparison.json"
TEST_CASES = REPO / "src" / "eval" / "test_cases.json"
# Blind judges' verdicts on meaning, keyed "file|system|run" (written by hand from
# the judges' files; the report reads it when present).
MEANING = REPO / "docs" / "stt_meaning_review.json"

# The voicebot's Whisper (STT_BACKEND=hf, HF_STT_PROVIDER=fal-ai) against Apertus 70B,
# the model of the rest of the pipeline, on the same CSCS server the bot uses.
PRODUCTION = "whisper large-v3 (HF fal-ai, language + prompt)"
# Only the fair pair: Apertus gets the same help as Whisper (language + vocabulary).
HEADLINE = [PRODUCTION, "apertus-v1-5-70b (CSCS, language + prompt)"]
APERTUS_70B = "swiss-ai/Apertus-v1.5-70B"

# Each system gets the audio path and the language of the case ("de" or "fr"),
# which in the app comes from the user's language setting.
SYSTEMS = {
    "whisper large-v3-turbo": lambda path, language: whisper_stt.transcribe(str(path), "large-v3-turbo"),
    "whisper large-v3": lambda path, language: whisper_stt.transcribe(str(path), "large-v3"),
    "whisper large-v3 (HF hf-inference)": lambda path, language: hf_stt.transcribe(path, "hf-inference"),
    "whisper large-v3 (HF hf-inference, language)": lambda path, language: hf_stt.transcribe(
        path, "hf-inference", language=language
    ),
    "whisper large-v3 (HF fal-ai)": lambda path, language: hf_stt.transcribe(path, "fal-ai"),
    "whisper large-v3 (HF fal-ai, language + prompt)": lambda path, language: hf_stt.transcribe(
        path, "fal-ai", language=language, prompt=stt_prompts.for_language(language)
    ),
    "whisper large-v3-turbo (MLX on the Mac, language + prompt)": lambda path, language: mlx_stt.transcribe(
        str(path), language=language, prompt=stt_prompts.for_language(language)
    ),
    "apertus-v1-5-8b": lambda path, language: apertus_stt.transcribe(path, "apertus-v1-5-8b"),
    "apertus-v1-5-70b": lambda path, language: apertus_stt.transcribe(path, "apertus-v1-5-70b"),
    # The two above ran on the Keera gateway on 4 Dec (cached); the ones below on CSCS (LLM_BASE_URL).
    "apertus-v1-5-70b (CSCS)": lambda path, language: apertus_stt.transcribe(path, APERTUS_70B),
    "apertus-v1-5-70b (CSCS, language + prompt)": lambda path, language: apertus_stt.transcribe(
        path, APERTUS_70B, language=language, vocabulary=stt_prompts.for_language(language)
    ),
}


def load_cases() -> list[dict]:
    """Test cases from data_description.md: audio file, dialect, reference text."""
    cases = []
    for block in re.split(r"^## ", (DATA / "data_description.md").read_text(), flags=re.M)[1:]:
        number = int(block.split(".", 1)[0])
        title = block.split("\n", 1)[0].split(". ", 1)[1].strip()
        variety = re.search(r"\*\*(?:Dialekt|Sprache):\*\* (.+)", block).group(1).strip()
        # French cases carry an FR and a DE text; the FR one is what was spoken.
        reference = re.search(r"\*\*Kundenfrage(?: \(FR\))?:\*\* „(.+?)“", block).group(1)
        # The description names one file as .mp4; the audio in data/ is always .wav.
        audio = next(DATA.glob(f"{number:02d}_*.wav"))
        language = "fr" if variety == "Französisch" else "de"
        cases.append(
            {"file": audio.name, "title": title, "variety": variety, "language": language, "reference": reference}
        )
    return cases


def load_key_items() -> dict[str, list[list[str]]]:
    """Key items per audio file, from the official cases of the main evaluation."""
    cases = json.loads(TEST_CASES.read_text())
    cases = cases if isinstance(cases, list) else cases["cases"]
    return {c["audio"]: c.get("key_items", []) for c in cases if c.get("audio")}


def runs_of(result: dict) -> list[dict]:
    """The first run and its repeats (--runs), without failed ones."""
    return [r for r in [result, *result.get("repeats", [])] if "text" in r]


# Spelled-out numbers in the references ("dix pour cent"), which a transcript may write as digits.
NUMBER_WORDS = {"zehn": "10", "dix": "10", "hundert": "100", "cent": "100", "tausend": "1000", "mille": "1000"}


def invented_numbers(reference: str, hypothesis: str) -> list[str]:
    """Numbers in the transcript that the speaker did not say (not in the reference).
    For a bot that calculates bills, an invented amount is the worst error."""
    words = metrics.normalize_tokens(reference)
    said = {t for t in words if t.isdigit()} | {NUMBER_WORDS[t] for t in words if t in NUMBER_WORDS}
    return [t for t in metrics.normalize_tokens(hypothesis) if t.isdigit() and t not in said]


def normalize(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).lower().replace("ß", "ss")
    text = re.sub(r"(?<=\d)['’.](?=\d{3})", "", text)  # 1'000 -> 1000
    text = re.sub(r"[^\w\s]", " ", text)
    return text.split()


def wer(reference: str, hypothesis: str) -> float:
    ref, hyp = normalize(reference), normalize(hypothesis)
    previous = list(range(len(hyp) + 1))
    for i, ref_word in enumerate(ref, 1):
        current = [i]
        for j, hyp_word in enumerate(hyp, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ref_word != hyp_word)))
        previous = current
    return previous[-1] / len(ref)


def load_results() -> dict:
    return json.loads(RESULTS.read_text()) if RESULTS.exists() else {}


def save_result(file: str, system: str, result: dict | None) -> None:
    # Re-read before writing, so runs of different systems can overlap.
    results = load_results()
    if result is None:
        results.get(file, {}).pop(system, None)
    else:
        results.setdefault(file, {})[system] = result
    RESULTS.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n")


def transcribe_case(transcribe, case: dict) -> dict:
    result = transcribe(DATA / case["file"], case["language"])
    result["wer"] = round(wer(case["reference"], result["text"]), 3)
    return result


def run(only: str | None, redo: str | None, runs: int = 1) -> dict:
    cases = load_cases()
    # System by system, so each Whisper model is loaded once.
    for system, transcribe in SYSTEMS.items():
        if only and only not in system:
            continue
        for case in cases:
            if redo and redo in system:
                save_result(case["file"], system, None)
            cached = load_results().get(case["file"], {}).get(system, {})
            if "text" not in cached:
                print(f"{system:24} {case['file']} ...", flush=True)
                try:
                    cached = transcribe_case(transcribe, case)
                except Exception as error:
                    cached = {"error": str(error)}
                    print(f"  failed: {error}", flush=True)
                save_result(case["file"], system, cached)
                if "text" not in cached:
                    continue
            while 1 + len(cached.get("repeats", [])) < runs:
                print(f"{system:24} {case['file']} run {2 + len(cached.get('repeats', []))} ...", flush=True)
                try:
                    repeat = transcribe_case(transcribe, case)
                except Exception as error:
                    print(f"  failed: {error}", flush=True)
                    break
                cached.setdefault("repeats", []).append(
                    {k: repeat[k] for k in ("text", "wer", "processing_seconds")}
                )
                save_result(case["file"], system, cached)
    return load_results()


def write_report(results: dict) -> None:
    cases = load_cases()
    key_items = load_key_items()
    systems = [s for s in SYSTEMS if any(s in results.get(c["file"], {}) for c in cases)]

    def runs(case: dict, system: str) -> list[dict]:
        return runs_of(results.get(case["file"], {}).get(system, {}))

    def recall(case: dict, text: str) -> float | None:
        return metrics.key_item_recall(key_items.get(case["file"], []), text)

    def mean(values: list[float]) -> float | None:
        return sum(values) / len(values) if values else None

    def case_mean(case: dict, system: str, measure) -> float | None:
        return mean([v for v in (measure(case, r) for r in runs(case, system)) if v is not None])

    def system_mean(system: str, measure, selected=None) -> float | None:
        return mean([v for c in (selected or cases) if (v := case_mean(c, system, measure)) is not None])

    def wer_of(case, r):
        return r["wer"]

    def keys_of(case, r):
        return recall(case, r["text"])

    def seconds_of(case, r):
        return r["processing_seconds"]

    def fmt(value: float | None, spec: str) -> str:
        return "–" if value is None else format(value, spec)

    def cell(case: dict, system: str, measure, spec: str) -> str:
        result = results.get(case["file"], {}).get(system, {})
        if not runs(case, system):
            return "error" if "error" in result else "–"
        return fmt(case_mean(case, system, measure), spec)

    def items_found(system: str, selected) -> str:
        found = total = 0
        for case in selected:
            items = key_items.get(case["file"], [])
            for r in runs(case, system):
                found += round(recall(case, r["text"]) * len(items))
                total += len(items)
        return f"{found}/{total}" if total else "–"

    def invented(system: str) -> str:
        all_runs = [(c, r) for c in cases for r in runs(c, system)]
        bad = sum(bool(invented_numbers(c["reference"], r["text"])) for c, r in all_runs)
        return f"{bad}/{len(all_runs)}" if all_runs else "–"

    def identical(system: str) -> str:
        repeated = [rs for c in cases if len(rs := runs(c, system)) > 1]
        same = sum(len({r["text"] for r in rs}) == 1 for rs in repeated)
        return f"{same}/{len(repeated)}" if repeated else "one run"

    meaning = json.loads(MEANING.read_text())["reviews"] if MEANING.exists() else {}

    def judged(system: str, selected, field: str, good) -> str:
        verdicts = [
            meaning[k]
            for c in selected
            for n in range(1, len(runs(c, system)) + 1)
            if (k := f"{c['file']}|{system}|{n}") in meaning
        ]
        return f"{sum(good(v[field]) for v in verdicts)}/{len(verdicts)}" if verdicts else "–"

    with_amounts = [c for c in cases if any(t.isdigit() for t in metrics.normalize_tokens(c["reference"]))]
    dialect = [c for c in cases if c["language"] == "de"]
    french = [c for c in cases if c["language"] == "fr"]
    headline = [s for s in HEADLINE if s in systems]

    lines = [
        "# Speech-to-text comparison: Whisper vs. Apertus audio input",
        "",
        "Generated by `src/stt/compare.py` from the 10 CSS audio files in `data/`.",
        "",
        "- **WER** = word error rate against the scripted customer question in",
        "  `data/data_description.md` (lower is better). The speakers spoke dialect, the",
        "  reference is Standard German, so the WER also counts legitimate rewordings and",
        "  number formatting (`300` vs. `dreihundert`).",
        "- **Key items** = the words the voicebot needs to answer (amounts, Franchise,",
        "  Selbstbehalt, ...), the `key_items` of each case in `src/eval/test_cases.json`,",
        "  as in the main evaluation's V1 (higher is better).",
        '- Systems marked "language" got the language of the case (`de` or `fr`) instead of',
        "  detecting it, as the app sends the user's language setting. \"prompt\" adds the",
        "  vocabulary for that language from `src/stt/stt_prompts.py`: for Whisper as the",
        "  text spoken before the audio, for Apertus in its instruction (`apertus_stt.py`).",
        "- Values of systems run several times (`--runs`) are means over the runs.",
        "- **Blind judges** (`docs/stt_meaning_review.json`): three judges who did not know",
        "  the system read each transcript against the reference and judged the meaning:",
        "  same question or not, amounts right, anything added that was not said. Spelling,",
        "  synonyms, dialect forms and number format do not count. Majority verdict.",
        "  This is the main measure: Swiss German has no fixed spelling, and the WER and",
        "  key items compare words, not meaning.",
        "",
        "## Whisper in the voicebot vs. Apertus 70B",
        "",
        f"`{PRODUCTION}` is what the voicebot uses (`STT_BACKEND=hf`). Apertus 70B is the",
        "model of the rest of the pipeline, on the same CSCS server the bot uses. Both get",
        "the same help (language and vocabulary) and write Standard German.",
        "",
        "| | " + " | ".join(headline) + " |",
        "| --- | " + " | ".join("---:" for _ in headline) + " |",
    ]
    rows = [
        ("Same question (blind judges), Swiss German", lambda s: judged(s, dialect, "meaning", lambda v: v == "same")),
        ("Same question (blind judges), French", lambda s: judged(s, french, "meaning", lambda v: v == "same")),
        ("Amounts right (blind judges), questions with amounts",
         lambda s: judged(s, with_amounts, "amounts", lambda v: v == "correct")),
        ("Adds things not said (blind judges)", lambda s: judged(s, cases, "invented", lambda v: v is True)),
        ("Key items found, all 10 files", lambda s: items_found(s, cases)),
        ("Key items found, Swiss German (8)", lambda s: items_found(s, dialect)),
        ("Key items found, French (2)", lambda s: items_found(s, french)),
        ("Transcripts with a number the speaker did not say", invented),
        ("Mean WER", lambda s: fmt(system_mean(s, wer_of), ".0%")),
        ("Mean WER, Swiss German", lambda s: fmt(system_mean(s, wer_of, dialect), ".0%")),
        ("Mean WER, French", lambda s: fmt(system_mean(s, wer_of, french), ".0%")),
        ("Mean seconds per file", lambda s: fmt(system_mean(s, seconds_of), ".1f")),
        ("Runs per file", lambda s: str(max((len(runs(c, s)) for c in cases), default=0))),
        ("Same transcript in every run", identical),
    ]
    for label, value in rows:
        lines.append(f"| {label} | " + " | ".join(value(s) for s in headline) + " |")

    def table(title: str, measure, spec: str, summaries) -> None:
        nonlocal lines
        lines += [
            "",
            f"## {title}",
            "",
            "| File | Variety | " + " | ".join(systems) + " |",
            "| --- | --- | " + " | ".join("---:" for _ in systems) + " |",
        ]
        for case in cases:
            row = " | ".join(cell(case, system, measure, spec) for system in systems)
            lines.append(f"| {case['file']} | {case['variety']} | {row} |")
        for label, value in summaries:
            lines.append(f"| **{label}** | | " + " | ".join(value(s) for s in systems) + " |")

    table(
        "Key items found",
        keys_of,
        ".0%",
        [("Key items found", lambda s: items_found(s, cases))],
    )
    table(
        "Word error rate",
        wer_of,
        ".0%",
        [
            ("Mean WER", lambda s: fmt(system_mean(s, wer_of), ".0%")),
            ("Mean seconds per file", lambda s: fmt(system_mean(s, seconds_of), ".1f")),
        ],
    )

    lines += ["", "## Transcripts", ""]
    for case in cases:
        lines += [f"### {case['file']} ({case['variety']}): {case['title']}", "", f"- **Reference:** {case['reference']}"]
        for system in systems:
            result = results.get(case["file"], {}).get(system)
            if result is None:
                continue
            if "error" in result:
                lines.append(f"- **{system}:** error: {result['error']}")
                continue
            for number, r in enumerate(runs_of(result), 1):
                label = system if len(runs_of(result)) == 1 else f"{system}, run {number}"
                if number > 1 and r["text"] == result["text"]:
                    lines.append(f"- **{label}:** same as run 1")
                    continue
                detail = f"WER {r['wer']:.0%}, key items {fmt(recall(case, r['text']), '.0%')}, {r['processing_seconds']} s"
                if result.get("language"):
                    detail += f", language {result['language']}"
                if extra := invented_numbers(case["reference"], r["text"]):
                    detail += f", numbers not said: {', '.join(extra)}"
                lines.append(f"- **{label}** ({detail}): {r['text']}")
        lines.append("")
    REPORT.write_text("\n".join(lines))
    print(f"wrote {REPORT.relative_to(REPO)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--only", help="run only systems whose name contains this text")
    parser.add_argument("--redo", help="discard cached results of systems whose name contains this text")
    parser.add_argument("--runs", type=int, default=1, help="transcribe each file this many times (default 1)")
    parser.add_argument("--report-only", action="store_true", help="rewrite the report from the cached results")
    args = parser.parse_args()
    write_report(load_results() if args.report_only else run(args.only, args.redo, args.runs))
