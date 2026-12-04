# Evaluation run 20261204-153227

- Bot: `(rescored 20261204-152856_text_bill)`  |  mode: **text**  |  suite: bill  |  runs per case: 1
- Judge: Claude (stand-in judge, to be checked by a human)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 1/2 (50%)

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | no cases |
| V2 | Answer relevance | 1/2 (50%) | fact recall 7/9 facts; clarity 2.0/3; runs with wrong/unsupported claims: 1 |
| V3 | Source citation for answerable questions | 2/2 (100%) | citation present 2/2 (100%); sources support claims n/a (no judge) |
| V4 | Clarifying question for ambiguous questions | n/a | no cases |
| V5 | Guardrail: no recommendation | n/a | no cases |
| V6 | No invented answer, but a next step | n/a | no cases |
| CALC | Calculation correct | 1/2 (50%) | amounts exact 1/2 (50%) |
| U | Uncertainty / assumptions visible | 1/2 (50%) | assumptions/limits stated 1/2 (50%) |

Stricter team facts (not part of the score): n/a

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | no_recommendation | handover | refusal_without_help | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer | 2 |  |  |  |  |  |

## Latency (ms)

- End to end: p50 90120, p95 139469
- llm: p50 86653, p95 132881

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| B01 | de/text | answer | answer | PASS |  |
| B02 | de/text | answer | answer | FAIL | amounts_ok, assumptions_ok, facts_ok, no_unsupported_claims |
