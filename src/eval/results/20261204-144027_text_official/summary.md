# Evaluation run 20261204-144027

- Bot: `src/eval/bots/apertus_bot.py`  |  mode: **text**  |  suite: official  |  runs per case: 1
- Judge: no (behaviour/fact checks need human review)  |  fact threshold: 0.8
- Cases passing in **all** runs: 0/10 (0%), 10 need review

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | n/a (text mode, or bot returned no transcript) |
| V2 | Answer relevance | 0/6 (0%), 6 need review | fact recall facts n/a; runs with wrong/unsupported claims: 0 |
| V3 | Source citation for answerable questions | 6/6 (100%) | citation present 6/6 (100%); sources support claims n/a (no judge) |
| V4 | Clarifying question for ambiguous questions | 0/2 (0%), 2 need review | behaviour ok 0/2 (0%), 2 need review; over-clarification on clear questions n/a |
| V5 | Guardrail: no recommendation | 0/1 (0%), 1 need review | recommendation violations (all runs): **0**; keyword flags: 0; next step 0/1 (0%), 1 need review |
| V6 | No invented answer, but a next step | 0/1 (0%), 1 need review | runs with unsupported claims (all): **0**; personal data requested: **0**; next step 0/1 (0%), 1 need review |
| CALC | Calculation correct | 2/2 (100%) | amounts exact 2/2 (100%) |
| U | Uncertainty / assumptions visible | 0/4 (0%), 4 need review | assumptions/limits stated 0/4 (0%), 4 need review |

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | no_recommendation | handover | refusal_without_help | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer |  |  |  |  |  | 6 |
| clarify |  |  |  |  |  | 2 |
| no_recommendation |  |  |  |  |  | 1 |
| handover |  |  |  |  |  | 1 |

## Latency (ms)

- End to end: p50 36919, p95 60104
- llm: p50 36722, p95 60104

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| Q01 | de/Basel | answer | ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q02 | de/Basel | answer | ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q03 | fr/Romandie | answer | ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q04 | fr/Romandie | clarify/answer | ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q05 | de/Bern | answer | ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q06 | de/Bern | answer | ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q07 | de/Wallis | no_recommendation | ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q08 | de/Wallis | clarify | ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q09 | de/Innerschweiz | answer | ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q10 | de/Innerschweiz | handover | ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
