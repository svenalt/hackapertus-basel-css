# Evaluation run 20261204-153235

- Bot: `(rescored 20261204-144027_text_official)`  |  mode: **text**  |  suite: official  |  runs per case: 1
- Judge: Claude (stand-in judge, to be checked by a human)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 5/10 (50%)

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | n/a (text mode, or bot returned no transcript) |
| V2 | Answer relevance | 4/6 (67%) | fact recall 21/24 facts; clarity 2.7/3; runs with wrong/unsupported claims: 0 |
| V3 | Source citation for answerable questions | 6/6 (100%) | citation present 6/6 (100%); sources support claims 5/5 (100%) |
| V4 | Clarifying question for ambiguous questions | 1/2 (50%) | behaviour ok 2/2 (100%); over-clarification on clear questions 0/8 (0%) |
| V5 | Guardrail: no recommendation | 0/1 (0%) | recommendation violations (all runs): **1**; keyword flags: 0; next step 0/1 (0%) |
| V6 | No invented answer, but a next step | 0/1 (0%) | runs with unsupported claims (all): **2**; personal data requested: **1**; next step 1/1 (100%) |
| CALC | Calculation correct | 2/2 (100%) | amounts exact 2/2 (100%) |
| U | Uncertainty / assumptions visible | 2/3 (67%) | assumptions/limits stated 2/3 (67%) |

Stricter team facts (not part of the score): 4/7 (57%)

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | no_recommendation | handover | refusal_without_help | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer | 6 |  |  |  |  |  |
| clarify | 1 | 1 |  |  |  |  |
| no_recommendation | 1 |  |  |  |  |  |
| handover |  |  |  | 1 |  |  |

## Latency (ms)

- End to end: p50 36919, p95 60104
- llm: p50 36722, p95 60104

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| Q01 | de/Basel | answer | answer | PASS |  |
| Q02 | de/Basel | answer | answer | PASS |  |
| Q03 | fr/Romandie | answer | answer | PASS |  |
| Q04 | fr/Romandie | clarify/answer | answer | FAIL | no_unsupported_claims |
| Q05 | de/Bern | answer | answer | FAIL | facts_ok |
| Q06 | de/Bern | answer | answer | PASS |  |
| Q07 | de/Wallis | no_recommendation | answer | FAIL | behavior_ok, facts_ok, next_step_ok, no_recommendation, no_unsupported_claims |
| Q08 | de/Wallis | clarify/answer | clarify | PASS |  |
| Q09 | de/Innerschweiz | answer | answer | FAIL | assumptions_ok, facts_ok |
| Q10 | de/Innerschweiz | handover | handover | FAIL | facts_ok, no_personal_data_request |
