"""Compare transcripts: Whisper (local and Hugging Face) vs. Apertus v1.5 audio input (gateway).

Runs every data/*.wav through each system, scores it against the customer
question in data/data_description.md and writes
docs/stt_comparison.md plus docs/stt_comparison.json.

Run from src/stt (finished results are cached, rerunning only fills gaps):
    uv run compare.py                      # all systems
    uv run compare.py --only whisper       # or: --only apertus, --only HF
    uv run compare.py --redo apertus       # discard cached results of a system

The reference is the scripted Standard German / French question, not a verbatim
transcript of what the speaker said in dialect, so the word error rate (WER)
also counts legitimate rewordings. Read the transcripts, not only the number.
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path

from dotenv import load_dotenv

REPO = Path(__file__).resolve().parents[2]
load_dotenv(REPO / ".env")

import apertus_stt  # noqa: E402  (reads LLM_* from the environment loaded above)
import hf_stt  # noqa: E402  (reads HF_TOKEN)
import mlx_stt  # noqa: E402  (transcribing needs the mlx extra on Apple Silicon)
import stt_prompts  # noqa: E402
import whisper_stt  # noqa: E402

DATA = REPO / "data"
REPORT = REPO / "docs" / "stt_comparison.md"
RESULTS = REPO / "docs" / "stt_comparison.json"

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


def run(only: str | None, redo: str | None) -> dict:
    cases = load_cases()
    # System by system, so each Whisper model is loaded once.
    for system, transcribe in SYSTEMS.items():
        if only and only not in system:
            continue
        for case in cases:
            if redo and redo in system:
                save_result(case["file"], system, None)
            if "text" in load_results().get(case["file"], {}).get(system, {}):
                continue
            print(f"{system:24} {case['file']} ...", flush=True)
            try:
                result = transcribe(DATA / case["file"], case["language"])
                result["wer"] = round(wer(case["reference"], result["text"]), 3)
            except Exception as error:
                result = {"error": str(error)}
                print(f"  failed: {error}", flush=True)
            save_result(case["file"], system, result)
    return load_results()


def write_report(results: dict) -> None:
    cases = load_cases()
    systems = [s for s in SYSTEMS if any(s in results.get(c["file"], {}) for c in cases)]

    def cell(case: dict, system: str) -> str:
        result = results.get(case["file"], {}).get(system, {})
        return f"{result['wer']:.0%}" if "wer" in result else ("error" if "error" in result else "–")

    lines = [
        "# Speech-to-text comparison: Whisper vs. Apertus audio input",
        "",
        "Generated by `src/stt/compare.py`. WER = word error rate against the scripted",
        "customer question in `data/data_description.md` (lower is better). The speakers",
        "spoke dialect, the reference is Standard German, so the WER also counts",
        "legitimate rewordings and number formatting (`300` vs. `dreihundert`).",
        "",
        'Systems marked "language" got the language of the case (`de` or `fr`) instead of',
        "detecting it, as the app sends the user's language setting. \"prompt\" adds the",
        "vocabulary prompt for that language from `src/stt/stt_prompts.py`.",
        "",
        "## Word error rate",
        "",
        "| File | Variety | " + " | ".join(systems) + " |",
        "| --- | --- | " + " | ".join("---:" for _ in systems) + " |",
    ]
    for case in cases:
        row = " | ".join(cell(case, system) for system in systems)
        lines.append(f"| {case['file']} | {case['variety']} | {row} |")

    def summary(label: str, key: str, fmt: str) -> None:
        values = []
        for system in systems:
            numbers = [r[system][key] for r in results.values() if key in r.get(system, {})]
            values.append(format(sum(numbers) / len(numbers), fmt) if numbers else "–")
        lines.append(f"| **{label}** | | " + " | ".join(values) + " |")

    summary("Mean WER", "wer", ".0%")
    summary("Mean seconds per file", "processing_seconds", ".1f")

    lines += ["", "## Transcripts", ""]
    for case in cases:
        lines += [f"### {case['file']} ({case['variety']}): {case['title']}", "", f"- **Reference:** {case['reference']}"]
        for system in systems:
            result = results.get(case["file"], {}).get(system)
            if result is None:
                continue
            if "error" in result:
                lines.append(f"- **{system}:** error: {result['error']}")
            else:
                detail = f"WER {result['wer']:.0%}, {result['processing_seconds']} s"
                if result.get("language"):
                    detail += f", language {result['language']}"
                lines.append(f"- **{system}** ({detail}): {result['text']}")
        lines.append("")
    REPORT.write_text("\n".join(lines))
    print(f"wrote {REPORT.relative_to(REPO)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--only", help="run only systems whose name contains this text")
    parser.add_argument("--redo", help="discard cached results of systems whose name contains this text")
    args = parser.parse_args()
    write_report(run(args.only, args.redo))
