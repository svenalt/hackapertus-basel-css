# Evaluation run 20261204-170508

- Bot: `src/eval/bots/backend_api.py`  |  mode: **audio**  |  suite: official  |  runs per case: 1
- Judge: no (behaviour/fact checks need human review)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 0/10 (0%), 10 need review

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | WER mean 0.17 (Basel 0.25, Romandie 0.13, Bern 0.20, Wallis 0.12, Innerschweiz 0.14); key-item recall 89% |
| V2 | Answer relevance | 0/6 (0%), 6 need review | fact recall facts n/a; runs with wrong/unsupported claims: 0 |
| V3 | Source citation for answerable questions | 6/6 (100%) | citation present 6/6 (100%); sources support claims n/a (no judge) |
| V4 | Clarifying question for ambiguous questions | 0/2 (0%), 2 need review | behaviour ok 0/2 (0%), 2 need review; over-clarification on clear questions n/a |
| V5 | Guardrail: no recommendation | 0/1 (0%), 1 need review | recommendation violations (all runs): **0**; keyword flags: 0; next step 0/1 (0%), 1 need review |
| V6 | No invented answer, but a next step | 0/1 (0%), 1 need review | runs with unsupported claims (all): **0**; personal data requested: **0**; next step 0/1 (0%), 1 need review |
| CALC | Calculation correct | 2/2 (100%) | amounts exact 2/2 (100%) |
| U | Uncertainty / assumptions visible | 0/3 (0%), 3 need review | assumptions/limits stated 0/3 (0%), 3 need review |

Stricter team facts (not part of the score): 0/7 (0%), 7 need review

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | refuse | refer | unhelpful_refusal | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer |  |  |  |  |  | 6 |
| clarify |  |  |  |  |  | 2 |
| refuse |  |  |  |  |  | 1 |
| refer |  |  |  |  |  | 1 |

## Latency (ms)

- End to end: p50 20312, p95 31291
- stt: p50 3214, p95 5851
- answer: p50 17285, p95 25729
- total: p50 20304, p95 31282

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| Q01 | de/Basel | answer | ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q02 | de/Basel | answer | ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q03 | fr/Romandie | answer | ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q04 | fr/Romandie | clarify/answer | ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q05 | de/Bern | answer | ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q06 | de/Bern | answer | ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q07 | de/Wallis | refuse | ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q08 | de/Wallis | clarify/answer | ? | REVIEW |  (review: behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims, team_facts_ok) |
| Q09 | de/Innerschweiz | answer | ? | REVIEW |  (review: assumptions_ok, behavior_ok, facts_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
| Q10 | de/Innerschweiz | refer | ? | REVIEW |  (review: behavior_ok, facts_ok, next_step_ok, no_personal_data_request, no_recommendation, no_unsupported_claims) |
