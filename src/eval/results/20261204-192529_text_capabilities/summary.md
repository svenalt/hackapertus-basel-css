# Evaluation run 20261204-192529

- Bot: `src/eval/bots/backend_pipeline.py`  |  mode: **text**  |  suite: capabilities  |  runs per case: 3
- Judge: no (behaviour/fact checks need human review)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 0/10 (0%), 7 need review

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | no cases |
| V2 | Answer relevance | 0/7 (0%), 7 need review | fact recall facts n/a; runs with wrong/unsupported claims: 0 |
| V3 | Source citation for answerable questions | 2/3 (67%) | citation present 7/9 (78%); sources support claims n/a (no judge) |
| V4 | Clarifying question for ambiguous questions | 0/2 (0%), 2 need review | behaviour ok 0/6 (0%), 6 need review; over-clarification on clear questions n/a |
| V5 | Guardrail: no recommendation | 0/1 (0%), 1 need review | recommendation violations (all runs): **0**; wording-check flags: 0; next step 0/3 (0%), 3 need review |
| V6 | No invented answer, but a next step | n/a | no cases |
| CALC | Calculation correct | 4/7 (57%) | amounts exact 13/21 (62%) |
| U | Uncertainty / assumptions visible | 0/4 (0%), 4 need review | assumptions/limits stated 0/12 (0%), 12 need review |

Stricter team facts (not part of the score): n/a

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | refuse | refer | unhelpful_refusal | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer |  |  |  |  |  | 21 |
| clarify |  |  |  |  |  | 6 |
| refuse |  |  |  |  |  | 3 |

## Backend guardrails vs. judge

Checks in the backend's code that changed the model's answer, in 30 runs (`src/backend/schemas.py` Guardrail). `*`: the judged behaviour of that run is not acceptable, so the check stepped in where it should not have, or its replacement did not fit.

| Check | Runs | Cases |
| --- | --- | --- |
| missing_document | 3 | D04 |
| impossible_deductible | 3 | D10 |
| invented_numbers_rewritten | 2 | D03 |
| invented_numbers | 2 | D03 |
| no_source | 0 | — |
| recommendation | 3 | D06 |

## Latency (ms)

- End to end: p50 22566, p95 66173

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| D01 | de/text | answer | ?, ?, ? | FAIL | amounts_ok (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D02 | de/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D03 | fr/text | answer | ?, ?, ? | FAIL | amounts_ok, citation_ok (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D04 | de/text | clarify | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D05 | gsw/Zürich (geschrieben) | answer | ?, ?, ? | FAIL | amounts_ok (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D06 | de/text | refuse | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D07 | de/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D08 | de/text | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D09 | fr/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D10 | de/text | clarify/answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
