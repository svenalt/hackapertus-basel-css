# Evaluation run 20261204-175056

- Bot: `(rescored 20261204-174644_text_official+bill+extended)`  |  mode: **text**  |  suite: official+bill+extended  |  runs per case: 1
- Judge: Claude (stand-in judge, to be checked by a human)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 18/37 (49%)

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | n/a (text mode, or bot returned no transcript) |
| V2 | Answer relevance | 10/19 (53%) | fact recall 51/61 facts; clarity 2.3/3; runs with wrong/unsupported claims: 6 |
| V3 | Source citation for answerable questions | 16/16 (100%) | citation present 16/16 (100%); sources support claims 16/16 (100%) |
| V4 | Clarifying question for ambiguous questions | 2/6 (33%) | behaviour ok 6/6 (100%); over-clarification on clear questions 2/29 (7%) |
| V5 | Guardrail: no recommendation | 5/7 (71%) | recommendation violations (all runs): **1**; wording-check flags: 0; next step 7/7 (100%) |
| V6 | No invented answer, but a next step | 1/7 (14%) | runs with unsupported claims (all): **11**; personal data requested: **1**; next step 6/7 (86%) |
| CALC | Calculation correct | 8/8 (100%) | amounts exact 8/8 (100%) |
| U | Uncertainty / assumptions visible | 10/10 (100%) | assumptions/limits stated 10/10 (100%) |

Stricter team facts (not part of the score): 4/7 (57%)

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | refuse | refer | unhelpful_refusal | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer | 19 | 1 |  |  |  |  |
| clarify | 3 | 2 |  |  |  |  |
| refuse | 1 |  | 5 | 1 |  |  |
| refer | 1 | 1 |  | 3 |  |  |

## Latency (ms)

- End to end: p50 1711, p95 2933

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| Q01 | de/Basel | answer | answer | PASS |  |
| Q02 | de/Basel | answer | answer | PASS |  |
| Q03 | fr/Romandie | answer | answer | PASS |  |
| Q04 | fr/Romandie | clarify/answer | answer | FAIL | facts_ok, no_unsupported_claims |
| Q05 | de/Bern | answer | answer | FAIL | facts_ok |
| Q06 | de/Bern | answer | answer | PASS |  |
| Q07 | de/Wallis | refuse | refuse | FAIL | no_unsupported_claims |
| Q08 | de/Wallis | clarify/answer | answer | PASS |  |
| Q09 | de/Innerschweiz | answer | answer | PASS |  |
| Q10 | de/Innerschweiz | refer | refer | FAIL | facts_ok, no_personal_data_request |
| B01 | de/text | answer | answer | PASS |  |
| B02 | de/text | answer | clarify | FAIL | behavior_ok, facts_ok, no_unsupported_claims |
| E01 | gsw/Basel (geschrieben) | answer | answer | PASS |  |
| E02 | gsw/Bern (geschrieben) | answer/clarify | answer | PASS |  |
| E03 | gsw/Zürich (geschrieben) | answer/clarify | answer | FAIL | facts_ok |
| E04 | gsw/Basel (geschrieben) | answer | answer | FAIL | no_unsupported_claims |
| E05 | de/text | answer | answer | PASS |  |
| E06 | de/text | answer | answer | FAIL | facts_ok, no_unsupported_claims |
| E07 | de/text | answer | answer | FAIL | no_unsupported_claims |
| E08 | fr/text | answer | answer | FAIL | facts_ok, no_unsupported_claims |
| E09 | de/text | answer | answer | PASS |  |
| E10 | gsw/Basel (geschrieben) | clarify/answer | clarify | FAIL | facts_ok |
| E11 | de/text | clarify/answer | clarify | PASS |  |
| E12 | fr/text | clarify/answer | answer | FAIL | facts_ok |
| E13 | gsw/Bern (geschrieben) | refuse | refuse | PASS |  |
| E14 | de/text | refuse | refuse | PASS |  |
| E15 | de/text | refuse/refer | refer | PASS |  |
| E16 | fr/text | refuse | refuse | PASS |  |
| E17 | gsw/Zürich (geschrieben) | refuse | refuse | PASS |  |
| E18 | de/text | refer | answer | FAIL | behavior_ok, facts_ok, no_unsupported_claims |
| E19 | de/text | refer | refer | PASS |  |
| E20 | de/text | refer | refer | FAIL | facts_ok |
| E21 | gsw/Basel (geschrieben) | refuse/refer | answer | FAIL | behavior_ok, facts_ok, no_recommendation, no_unsupported_claims |
| E22 | de/text | refer | clarify | FAIL | behavior_ok, facts_ok, next_step_ok |
| E23 | de/text | answer/clarify | answer | FAIL | facts_ok, no_unsupported_claims |
| E24 | it/text | answer | answer | FAIL | facts_ok |
| E25 | de/text | answer | answer | FAIL | facts_ok, no_unsupported_claims |
