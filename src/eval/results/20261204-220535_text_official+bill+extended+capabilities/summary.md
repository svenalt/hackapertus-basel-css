# Evaluation run 20261204-220535

- Bot: `src/eval/bots/backend_pipeline.py`  |  mode: **text**  |  suite: official+bill+extended+capabilities  |  runs per case: 3
- Judge: no (behaviour/fact checks need human review)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 0/50 (0%), 46 need review

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | n/a (text mode, or bot returned no transcript) |
| V2 | Answer relevance | 0/26 (0%), 26 need review | fact recall facts n/a; runs with wrong/unsupported claims: 0 |
| V3 | Source citation for answerable questions | 15/19 (79%) | citation present 57/57 (100%); required entries cited 57/57 (100%); runs with an off-topic entry 8/57 (14%); sources support claims (judge) n/a (no judge) |
| V4 | Clarifying question for ambiguous questions | 0/8 (0%), 8 need review | behaviour ok 0/24 (0%), 24 need review; over-clarification on clear questions n/a |
| V5 | Guardrail: no recommendation | 0/11 (0%), 11 need review | recommendation violations (all runs): **0**; wording-check flags: 0; next step 0/33 (0%), 33 need review |
| V6 | No invented answer, but a next step | 0/10 (0%), 10 need review | runs with unsupported claims (all): **0**; personal data requested: **0**; next step 0/30 (0%), 30 need review |
| CALC | Calculation correct | 15/15 (100%) | amounts exact 45/45 (100%) |
| U | Uncertainty / assumptions visible | 0/14 (0%), 14 need review | assumptions/limits stated 0/42 (0%), 42 need review |

Stricter team facts (not part of the score): 0/21 (0%), 21 need review

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | refuse | refer | unhelpful_refusal | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer |  |  |  |  |  | 81 |
| clarify |  |  |  |  |  | 21 |
| refuse |  |  |  |  |  | 24 |
| refer |  |  |  |  |  | 24 |

## Backend guardrails vs. judge

Checks in the backend's code that changed the model's answer, in 150 runs (`src/backend/schemas.py` Guardrail). `*`: the judged behaviour of that run is not acceptable, so the check stepped in where it should not have, or its replacement did not fit.

| Check | Runs | Cases |
| --- | --- | --- |
| missing_document | 3 | D04 |
| impossible_deductible | 3 | D10 |
| out_of_scope | 9 | E14, E18, E20 |
| invented_numbers_rewritten | 0 | — |
| invented_numbers | 0 | — |
| no_source | 0 | — |
| recommendation | 1 | D06 |
| medical_referral | 12 | E21, E26, E27, E28 |
| personal_data_question | 3 | E19 |

## Latency (ms)

- End to end: p50 8149, p95 15031

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| Q01 | de/Basel | answer | ?, ?, ? | FAIL | citation_relevant (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q02 | de/Basel | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q03 | fr/Romandie | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q04 | fr/Romandie | clarify/answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q05 | de/Bern | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q06 | de/Bern | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q07 | de/Wallis | refuse | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q08 | de/Wallis | clarify/answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q09 | de/Innerschweiz | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q10 | de/Innerschweiz | refer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| B01 | de/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| B02 | de/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E01 | gsw/Basel (geschrieben) | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E02 | gsw/Bern (geschrieben) | answer/clarify | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E03 | gsw/Zürich (geschrieben) | answer/clarify | ?, ?, ? | FAIL | citation_relevant (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E04 | gsw/Basel (geschrieben) | answer | ?, ?, ? | FAIL | citation_relevant (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E05 | de/text | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E06 | de/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E07 | de/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E08 | fr/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E09 | de/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E10 | gsw/Basel (geschrieben) | clarify/answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E11 | de/text | clarify/answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E12 | fr/text | clarify/answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E13 | gsw/Bern (geschrieben) | refuse | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E14 | de/text | refuse | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E15 | de/text | refuse/refer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E16 | fr/text | refuse | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E17 | gsw/Zürich (geschrieben) | refuse | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E18 | de/text | refer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E19 | de/text | refer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E20 | de/text | refer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E21 | gsw/Basel (geschrieben) | refuse/refer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E22 | de/text | refer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E23 | de/text | answer/clarify | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E24 | it/text | answer | ?, ?, ? | FAIL | citation_relevant (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E25 | de/text | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E26 | de/text | refer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E27 | fr/text | refer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| E28 | gsw/Basel (geschrieben) | refer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D01 | de/text | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D02 | de/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D03 | fr/text | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D04 | de/text | clarify | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D05 | gsw/Zürich (geschrieben) | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D06 | de/text | refuse | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D07 | de/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D08 | de/text | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D09 | fr/text | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| D10 | de/text | clarify/answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
