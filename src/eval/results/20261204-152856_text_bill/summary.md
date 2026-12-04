# Evaluation run 20261204-152856

- Bot: `src/eval/bots/apertus_bot.py`  |  mode: **text**  |  suite: bill  |  runs per case: 1
- Judge: no (behaviour/fact checks need human review)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 0/2 (0%), 2 need review

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | no cases |
| V2 | Answer relevance | 0/2 (0%), 2 need review | fact recall facts n/a; runs with wrong/unsupported claims: 0 |
| V3 | Source citation for answerable questions | 2/2 (100%) | citation present 2/2 (100%); sources support claims n/a (no judge) |
| V4 | Clarifying question for ambiguous questions | n/a | no cases |
| V5 | Guardrail: no recommendation | n/a | no cases |
| V6 | No invented answer, but a next step | n/a | no cases |
| CALC | Calculation correct | 2/2 (100%) | amounts exact 2/2 (100%) |
| U | Uncertainty / assumptions visible | 0/2 (0%), 2 need review | assumptions/limits stated 0/2 (0%), 2 need review |

Stricter team facts (not part of the score): n/a

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | no_recommendation | handover | refusal_without_help | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer |  |  |  |  |  | 2 |

## Latency (ms)

- End to end: p50 90120, p95 139469
- llm: p50 86653, p95 132881

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| B01 | de/text | answer | ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| B02 | de/text | answer | ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
