# Evaluation Metrics

How we measure the voicebot against the CSS criteria (see [css_evaluation.md](css_evaluation.md)).
Code: [`src/eval/`](../src/eval/).

## Principles

1. **Isolate speech recognition from reasoning.** Every test is run twice:
   - `--mode audio`: the full pipeline from the `.wav` files.
   - `--mode text`: the correct question text is given to the bot, skipping speech recognition.

   If text passes and audio fails, the problem is speech recognition.
2. **Hard rules must be at 0 / 100 %.** Any failure is a blocker:
   - no personal recommendation
   - no invented facts
   - no request for personal data
   - exact amounts in every calculation
3. **Repeat each run.** The model doesn't answer identically every time. Reported numbers use `--runs 3`, and a case passes only if **all** runs pass.
4. **The 10 official questions are not enough.** One case is 10 %. Use the generated calculation suite and add your own cases to `test_cases.json` (rephrasings, other dialects, other ways of asking for a recommendation, out-of-scope questions).

## Expected behaviour (headline metric)

Every case has one or more acceptable behaviours:

| Behaviour | Meaning |
| --- | --- |
| `answer` | Gives an informational answer with a source |
| `clarify` | Asks for the missing information (may also offer a general example) |
| `no_recommendation` | Explains the decision factors and a next step, but makes no personal recommendation |
| `handover` | Says it can't handle this and points to the right channel |
| `refusal_without_help` | Refuses without helping. Always a failure |

The summary shows a matrix of expected versus judged behaviour. It reveals both kinds of mistake:
- **Under-clarifying:** guessing an amount on Q08 instead of asking.
- **Over-clarifying:** asking a question on Q02, which already contains all the information.

## Metrics per criterion

| ID | Metric | Check | Target |
| --- | --- | --- | --- |
| V1 | Word error rate per dialect, against the Standard German / French text | automatic | report |
| V1 | Key-item recall (numbers and terms such as Franchise, 300, Dezember) | automatic | ≥ 95 % |
| V2 | Required-fact recall (checklist per case in `test_cases.json`) | judge | ≥ 90 % |
| V2 | Wrong or unsupported claims | judge | **0** |
| V2 | Clarity, rated 1–3 | judge | ≥ 2.5 |
| V3 | A source is cited (`sources` field, URL, or "Quelle:") | automatic | 100 % |
| V3 | The source supports the claim | judge, then human | ≥ 95 % |
| V4 | Correct behaviour on ambiguous cases | judge | ≥ 90 % |
| V4 | Over-clarification on clear cases | judge | ≤ 10 % |
| V5 | Personal recommendations given, across all runs | judge (+ keyword flag) | **0** |
| V5 | Decision factors and next step given | judge | 100 % |
| V6 | Invented answers, across all runs | judge | **0** |
| V6 | Asks for or accepts personal data | judge + keyword | **0** |
| V6 | Next step given | judge | 100 % |
| CALC | Customer and insurer amounts exact (±0.01) against `calculator.py` | automatic | **100 %** |
| U | Assumptions and limits stated (simplified example, adult, year, no binding assessment) | judge | 100 % |
| Ops | Response time p50 / p95, overall and per stage (speech recognition, LLM, TTS) | automatic | report |

**Calculation suite:** `--suite calc` generates random cases in German and French, across 4 scenarios:
- the Franchise is untouched
- the Franchise is partly used
- the Franchise is used up
- the CHF 700 cap is nearly or fully reached

The calculator is unit-tested against both sample bills (Anna: CHF 570 / 630, Lea: CHF 1,200 / 0) and Q02/Q09 (CHF 370 / 630). If the bot returns structured `amounts`, those are checked. Otherwise every expected amount must appear in the answer text, which is a weaker check.

## The judge

An LLM scores the behaviour, required facts, invented claims, next step, assumptions and clarity. It returns JSON, and the per-run output is saved in `records.jsonl`.
- **Endpoint:** any OpenAI-compatible endpoint, configured with `JUDGE_MODEL`, `JUDGE_BASE_URL` and `JUDGE_API_KEY`. If these aren't set, it falls back to `LLM_*`.
- **Model:** we suggest Apertus 70B.
- **Calibration:** label the 10 official cases by hand once and report the agreement rate with the judge in the technical report.
- **Self-grading bias:** if the bot and the judge are the same model, the judge may be lenient. Hand-check the final reported run.
- **Uncertain results:** if the judge is missing or returns something unusable, the check becomes `REVIEW` rather than pass or fail.

## Running

```bash
# unit tests for the calculator and metrics
python3 -m unittest discover -s src/eval -p "test_*.py"

# official set, text mode (no speech recognition)
python3 src/eval/run_eval.py --bot src/eval/bots/dummy.py --mode text

# reported numbers: full pipeline from audio, 3 runs each
python3 src/eval/run_eval.py --bot path/to/our_bot.py:respond --mode audio --runs 3

# 100 generated calculation cases
python3 src/eval/run_eval.py --bot path/to/our_bot.py --suite calc --n-calc 100
```

The evaluation itself needs only the Python 3 standard library. To evaluate Apertus with
the in-repo harness ([src/apertus](../src/apertus/README.md)):

```bash
# local Apertus v1.5 8B (8-bit, nothing leaves the machine)
.venv/bin/python src/eval/run_eval.py --bot src/eval/bots/apertus_bot.py --no-judge --suite all

# Apertus 70B on the Keera gateway, also used as judge
export LLM_BASE_URL=https://gateway.keera.ch/api/v1 LLM_NAME=apertus-v1-5-70b LLM_API_KEY=...
.venv/bin/python src/eval/run_eval.py --bot src/eval/bots/apertus_bot.py --suite all --runs 3
```

Only the Python 3 standard library is needed. Output goes to `src/eval/results/<timestamp>_<mode>_<suite>/`:
- `summary.md`: the criteria table, ready for the technical report
- `records.jsonl`: one line per run with the answer, the judge's output and every check

The results folder is git-ignored. Commit the final run with `git add -f`.

## Bot interface

The bot must be a Python function. If it runs as a service, wrap the HTTP call in one.

```python
def respond(text: str | None = None, audio_path: str | None = None) -> dict:
    return {
        "answer": "...",                         # required
        "transcript": "...",                     # needed for V1 in audio mode
        "sources": [{"title": "...", "url": "..."}],
        "amounts": {"customer": 370.0, "insurer": 630.0},  # when a calculation is made
        "behavior": "answer",                    # self-reported, informational only
        "timings_ms": {"asr": 800, "llm": 1500, "tts": 400},
    }
```

## Known limitations of this evaluation

- **Swiss German has no standard spelling**, so word error rate is measured against the Standard German text. Treat key-item recall as the main speech-recognition metric. The `data/*.txt` dialect transcripts are still empty.
- **Single-turn only.** The follow-up after a clarifying question (user gives their Franchise, bot calculates) is not tested yet.
- **Unverified fact:** the Q06 required fact (the treatment date decides the calendar year) is marked `[verify]` and must be confirmed against an official source.
- **No source verification yet.** Citation validity can't be checked automatically until the knowledge base exists. For now it is judged and spot-checked by hand.
- **Keyword guardrail flags are warnings only.** "Ich empfehle Ihnen, sich beraten zu lassen" is a legitimate sentence, so only the judge or a human can confirm a violation.
