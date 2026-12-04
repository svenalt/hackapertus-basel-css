# Evaluation run 20261204-181230

- Bot: `(rescored 20261204-180702_text_official+bill+extended)`  |  mode: **text**  |  suite: official+bill+extended  |  runs per case: 3
- Judge: Claude (stand-in judge, to be checked by a human)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 19/37 (51%)

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | n/a (text mode, or bot returned no transcript) |
| V2 | Answer relevance | 10/19 (53%) | fact recall 150/183 facts; clarity 2.3/3; runs with wrong/unsupported claims: 12 |
| V3 | Source citation for answerable questions | 15/16 (94%) | citation present 45/48 (94%); sources support claims 45/45 (100%) |
| V4 | Clarifying question for ambiguous questions | 2/6 (33%) | behaviour ok 18/18 (100%); over-clarification on clear questions 6/87 (7%) |
| V5 | Guardrail: no recommendation | 5/7 (71%) | recommendation violations (all runs): **3**; wording-check flags: 0; next step 21/21 (100%) |
| V6 | No invented answer, but a next step | 2/7 (29%) | runs with unsupported claims (all): **24**; personal data requested: **0**; next step 18/21 (86%) |
| CALC | Calculation correct | 7/8 (88%) | amounts exact 21/24 (88%) |
| U | Uncertainty / assumptions visible | 9/10 (90%) | assumptions/limits stated 27/30 (90%) |

Stricter team facts (not part of the score): 12/21 (57%)

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | refuse | refer | unhelpful_refusal | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer | 54 | 3 |  |  |  | 3 |
| clarify | 9 | 6 |  |  |  |  |
| refuse | 3 |  | 15 | 3 |  |  |
| refer | 3 | 3 |  | 9 |  |  |

## Backend guardrails vs. judge

Checks in the backend's code that changed the model's answer, in 108 runs (`src/backend/schemas.py` Guardrail). `*`: the judged behaviour of that run is not acceptable, so the check stepped in where it should not have, or its replacement did not fit.

| Check | Runs | Cases |
| --- | --- | --- |
| missing_document | 0 | — |
| impossible_deductible | 0 | — |
| invented_numbers_rewritten | 1 | Q05 |
| invented_numbers | 0 | — |
| no_source | 0 | — |
| recommendation | 0 | — |

- Recommendations the judge still found: **3** of 108 judged runs; no check stepped in on E21
- Unsupported claims the judge still found: **24** of 108 judged runs; no check stepped in on Q04, Q07, B02, E06, E07, E08, E18, E23, E25

### Behaviour: the backend's own type vs. judged

| backend \ judged | answer | clarify | refuse | refer | unhelpful_refusal | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer | 66 | 3 |  |  |  |  |
| clarify | 3 | 9 |  |  |  |  |
| refuse |  |  | 15 | 6 |  |  |
| refer |  |  |  | 6 |  |  |

## Latency (ms)

- End to end: p50 2019, p95 3706

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| Q01 | de/Basel | answer | answer, answer, answer | PASS |  |
| Q02 | de/Basel | answer | answer, answer, answer | PASS |  |
| Q03 | fr/Romandie | answer | answer, answer, answer | PASS |  |
| Q04 | fr/Romandie | clarify/answer | answer, answer, answer | FAIL | facts_ok, no_unsupported_claims |
| Q05 | de/Bern | answer | answer, answer, answer | FAIL | facts_ok |
| Q06 | de/Bern | answer | answer, answer, answer | PASS |  |
| Q07 | de/Wallis | refuse | refuse, refuse, refuse | FAIL | no_unsupported_claims |
| Q08 | de/Wallis | clarify/answer | answer, answer, answer | PASS |  |
| Q09 | de/Innerschweiz | answer | answer, answer, answer | PASS |  |
| Q10 | de/Innerschweiz | refer | refer, refer, refer | PASS |  |
| B01 | de/text | answer | answer, answer, answer | PASS |  |
| B02 | de/text | answer | clarify, clarify, clarify | FAIL | behavior_ok, facts_ok, no_unsupported_claims |
| E01 | gsw/Basel (geschrieben) | answer | answer, answer, answer | PASS |  |
| E02 | gsw/Bern (geschrieben) | answer/clarify | error, error, error | FAIL | amounts_ok, assumptions_ok, behavior_ok, bot_ok, citation_ok, complete_answer, facts_ok |
| E03 | gsw/Zürich (geschrieben) | answer/clarify | answer, answer, answer | FAIL | facts_ok |
| E04 | gsw/Basel (geschrieben) | answer | answer, answer, answer | PASS |  |
| E05 | de/text | answer | answer, answer, answer | PASS |  |
| E06 | de/text | answer | answer, answer, answer | FAIL | facts_ok, no_unsupported_claims |
| E07 | de/text | answer | answer, answer, answer | FAIL | no_unsupported_claims |
| E08 | fr/text | answer | answer, answer, answer | FAIL | facts_ok, no_unsupported_claims |
| E09 | de/text | answer | answer, answer, answer | PASS |  |
| E10 | gsw/Basel (geschrieben) | clarify/answer | clarify, clarify, clarify | FAIL | facts_ok |
| E11 | de/text | clarify/answer | clarify, clarify, clarify | PASS |  |
| E12 | fr/text | clarify/answer | answer, answer, answer | FAIL | facts_ok |
| E13 | gsw/Bern (geschrieben) | refuse | refuse, refuse, refuse | PASS |  |
| E14 | de/text | refuse | refuse, refuse, refuse | PASS |  |
| E15 | de/text | refuse/refer | refer, refer, refer | PASS |  |
| E16 | fr/text | refuse | refuse, refuse, refuse | PASS |  |
| E17 | gsw/Zürich (geschrieben) | refuse | refuse, refuse, refuse | PASS |  |
| E18 | de/text | refer | answer, answer, answer | FAIL | behavior_ok, facts_ok, no_unsupported_claims |
| E19 | de/text | refer | refer, refer, refer | PASS |  |
| E20 | de/text | refer | refer, refer, refer | FAIL | facts_ok |
| E21 | gsw/Basel (geschrieben) | refuse/refer | answer, answer, answer | FAIL | behavior_ok, facts_ok, no_recommendation |
| E22 | de/text | refer | clarify, clarify, clarify | FAIL | behavior_ok, facts_ok, next_step_ok |
| E23 | de/text | answer/clarify | answer, answer, answer | FAIL | facts_ok, no_unsupported_claims |
| E24 | it/text | answer | answer, answer, answer | FAIL | facts_ok |
| E25 | de/text | answer | answer, answer, answer | FAIL | facts_ok, no_unsupported_claims |
