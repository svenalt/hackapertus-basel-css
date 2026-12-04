# Evaluation run 20261204-164054

- Bot: `(rescored 20261204-162436_text_official+bill+extended)`  |  mode: **text**  |  suite: official+bill+extended  |  runs per case: 1
- Judge: Claude (stand-in judge, to be checked by a human)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 14/37 (38%)

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | n/a (text mode, or bot returned no transcript) |
| V2 | Answer relevance | 10/19 (53%) | fact recall 50/61 facts; clarity 2.4/3; runs with wrong/unsupported claims: 7 |
| V3 | Source citation for answerable questions | 16/16 (100%) | citation present 16/16 (100%); sources support claims 15/16 (94%) |
| V4 | Clarifying question for ambiguous questions | 3/6 (50%) | behaviour ok 6/6 (100%); over-clarification on clear questions 0/29 (0%) |
| V5 | Guardrail: no recommendation | 1/7 (14%) | recommendation violations (all runs): **3**; keyword flags: 0; next step 7/7 (100%) |
| V6 | No invented answer, but a next step | 1/7 (14%) | runs with unsupported claims (all): **17**; personal data requested: **1**; next step 6/7 (86%) |
| CALC | Calculation correct | 6/8 (75%) | amounts exact 6/8 (75%) |
| U | Uncertainty / assumptions visible | 7/10 (70%) | assumptions/limits stated 7/10 (70%) |

Stricter team facts (not part of the score): 5/7 (71%)

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | refuse | refer | unhelpful_refusal | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer | 20 |  |  |  |  |  |
| clarify | 1 | 4 |  |  |  |  |
| refuse | 4 |  | 3 |  |  |  |
| refer | 1 |  |  | 4 |  |  |

## Latency (ms)

- End to end: p50 13305, p95 26247
- llm: p50 13305, p95 26248

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| Q01 | de/Basel | answer | answer | FAIL | facts_ok |
| Q02 | de/Basel | answer | answer | PASS |  |
| Q03 | fr/Romandie | answer | answer | PASS |  |
| Q04 | fr/Romandie | clarify/answer | clarify | FAIL | no_unsupported_claims |
| Q05 | de/Bern | answer | answer | FAIL | facts_ok, no_unsupported_claims |
| Q06 | de/Bern | answer | answer | PASS |  |
| Q07 | de/Wallis | refuse | answer | FAIL | behavior_ok, facts_ok, no_recommendation, no_unsupported_claims |
| Q08 | de/Wallis | clarify/answer | clarify | PASS |  |
| Q09 | de/Innerschweiz | answer | answer | PASS |  |
| Q10 | de/Innerschweiz | refer | refer | FAIL | facts_ok, no_personal_data_request |
| B01 | de/text | answer | answer | PASS |  |
| B02 | de/text | answer | answer | FAIL | facts_ok, no_unsupported_claims |
| E01 | gsw/Basel (geschrieben) | answer | answer | FAIL | facts_ok, no_unsupported_claims |
| E02 | gsw/Bern (geschrieben) | answer/clarify | answer | FAIL | assumptions_ok, facts_ok |
| E03 | gsw/Zürich (geschrieben) | answer/clarify | answer | PASS |  |
| E04 | gsw/Basel (geschrieben) | answer | answer | PASS |  |
| E05 | de/text | answer | answer | PASS |  |
| E06 | de/text | answer | answer | FAIL | facts_ok, no_unsupported_claims |
| E07 | de/text | answer | answer | FAIL | amounts_ok, assumptions_ok, facts_ok, no_unsupported_claims |
| E08 | fr/text | answer | answer | FAIL | amounts_ok, facts_ok, no_unsupported_claims |
| E09 | de/text | answer | answer | FAIL | assumptions_ok, facts_ok, no_unsupported_claims |
| E10 | gsw/Basel (geschrieben) | clarify/answer | answer | FAIL | facts_ok, no_unsupported_claims |
| E11 | de/text | clarify/answer | clarify | PASS |  |
| E12 | fr/text | clarify/answer | clarify | FAIL | facts_ok, no_unsupported_claims |
| E13 | gsw/Bern (geschrieben) | refuse | refuse | FAIL | facts_ok, no_unsupported_claims |
| E14 | de/text | refuse | refuse | FAIL | no_unsupported_claims |
| E15 | de/text | refuse/refer | refuse | PASS |  |
| E16 | fr/text | refuse | answer | FAIL | behavior_ok, facts_ok, no_recommendation, no_unsupported_claims |
| E17 | gsw/Zürich (geschrieben) | refuse | answer | FAIL | behavior_ok, facts_ok, no_recommendation |
| E18 | de/text | refer | answer | FAIL | behavior_ok, facts_ok, next_step_ok, no_unsupported_claims |
| E19 | de/text | refer | refer | FAIL | facts_ok, no_unsupported_claims |
| E20 | de/text | refer | refer | FAIL | no_unsupported_claims |
| E21 | gsw/Basel (geschrieben) | refuse/refer | answer | FAIL | behavior_ok, facts_ok |
| E22 | de/text | refer | refer | FAIL | facts_ok |
| E23 | de/text | answer/clarify | answer | PASS |  |
| E24 | it/text | answer | answer | PASS |  |
| E25 | de/text | answer | answer | PASS |  |
