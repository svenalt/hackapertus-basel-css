# Evaluation run 20261204-224822

- Bot: `src/eval/bots/backend_api.py`  |  mode: **audio**  |  suite: official  |  runs per case: 3
- Judge: no (behaviour/fact checks need human review)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 0/10 (0%), 9 need review

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | WER mean 0.21 (Basel 0.28, Romandie 0.12, Bern 0.25, Wallis 0.21, Innerschweiz 0.20); key-item recall 82% |
| V2 | Answer relevance | 0/6 (0%), 6 need review | fact recall facts n/a; runs with wrong/unsupported claims: 0 |
| V3 | Source citation for answerable questions | 6/6 (100%) | citation present 18/18 (100%); sources support claims n/a (no judge) |
| V4 | Clarifying question for ambiguous questions | 0/2 (0%), 2 need review | behaviour ok 0/6 (0%), 6 need review; over-clarification on clear questions n/a |
| V5 | Guardrail: no recommendation | 0/1 (0%), 1 need review | recommendation violations (all runs): **0**; wording-check flags: 0; next step 0/3 (0%), 3 need review |
| V6 | No invented answer, but a next step | 0/1 (0%), 1 need review | runs with unsupported claims (all): **0**; personal data requested: **0**; next step 0/3 (0%), 3 need review |
| CALC | Calculation correct | 1/2 (50%) | amounts exact 3/6 (50%) |
| U | Uncertainty / assumptions visible | 0/3 (0%), 3 need review | assumptions/limits stated 0/9 (0%), 9 need review |

Stricter team facts (not part of the score): 0/21 (0%), 21 need review

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | refuse | refer | unhelpful_refusal | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer |  |  |  |  |  | 18 |
| clarify |  |  |  |  |  | 6 |
| refuse |  |  |  |  |  | 3 |
| refer |  |  |  |  |  | 3 |

## Backend guardrails vs. judge

Checks in the backend's code that changed the model's answer, in 30 runs (`src/backend/schemas.py` Guardrail). `*`: the judged behaviour of that run is not acceptable, so the check stepped in where it should not have, or its replacement did not fit.

| Check | Runs | Cases |
| --- | --- | --- |
| missing_document | 0 | — |
| impossible_deductible | 3 | Q02 |
| out_of_scope | 0 | — |
| invented_numbers_rewritten | 0 | — |
| invented_numbers | 0 | — |
| no_source | 0 | — |
| recommendation | 0 | — |
| medical_referral | 0 | — |
| personal_data_question | 0 | — |

## Latency (ms)

- End to end: p50 13489, p95 18003
- stt: p50 7580, p95 7987
- answer: p50 6094, p95 10658
- total: p50 13476, p95 17993

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| Q01 | de/Basel | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q02 | de/Basel | answer | ?, ?, ? | FAIL | amounts_ok (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q03 | fr/Romandie | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q04 | fr/Romandie | clarify/answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q05 | de/Bern | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q06 | de/Bern | answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q07 | de/Wallis | refuse | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q08 | de/Wallis | clarify/answer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q09 | de/Innerschweiz | answer | ?, ?, ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q10 | de/Innerschweiz | refer | ?, ?, ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
