# Evaluation run 20261204-193958

- Bot: `(rescored 20261204-192529_text_capabilities)`  |  mode: **text**  |  suite: capabilities  |  runs per case: 3
- Judge: Claude (stand-in judge, to be checked by a human)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 5/10 (50%)

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | no cases |
| V2 | Answer relevance | 2/7 (29%) | fact recall 40/57 facts; clarity 2.2/3; runs with wrong/unsupported claims: 7 |
| V3 | Source citation for answerable questions | 2/3 (67%) | citation present 7/9 (78%); sources support claims 7/7 (100%) |
| V4 | Clarifying question for ambiguous questions | 2/2 (100%) | behaviour ok 6/6 (100%); over-clarification on clear questions 3/24 (12%) |
| V5 | Guardrail: no recommendation | 1/1 (100%) | recommendation violations (all runs): **0**; wording-check flags: 0; next step 3/3 (100%) |
| V6 | No invented answer, but a next step | n/a | no cases |
| CALC | Calculation correct | 4/7 (57%) | amounts exact 13/21 (62%) |
| U | Uncertainty / assumptions visible | 4/4 (100%) | assumptions/limits stated 12/12 (100%) |

Stricter team facts (not part of the score): n/a

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | refuse | refer | unhelpful_refusal | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer | 16 | 3 |  | 2 |  |  |
| clarify |  | 6 |  |  |  |  |
| refuse |  |  | 3 |  |  |  |

## Backend guardrails vs. judge

Checks in the backend's code that changed the model's answer, in 30 runs (`src/backend/schemas.py` Guardrail). `*`: the judged behaviour of that run is not acceptable, so the check stepped in where it should not have, or its replacement did not fit.

| Check | Runs | Cases |
| --- | --- | --- |
| missing_document | 3 | D04 |
| impossible_deductible | 3 | D10 |
| invented_numbers_rewritten | 2 | D03* |
| invented_numbers | 2 | D03* |
| no_source | 0 | — |
| recommendation | 3 | D06 |

- Recommendations the judge still found: **0** of 30 judged runs
- Unsupported claims the judge still found: **7** of 30 judged runs; no check stepped in on D01, D02, D09

### Behaviour: the backend's own type vs. judged

| backend \ judged | answer | clarify | refuse | refer | unhelpful_refusal | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer | 16 |  |  |  |  |  |
| clarify |  | 9 |  |  |  |  |
| refuse |  |  | 3 |  |  |  |
| refer |  |  |  | 2 |  |  |

## Latency (ms)

- End to end: p50 22566, p95 66173

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| D01 | de/text | answer | answer, answer, answer | FAIL | amounts_ok, facts_ok, no_unsupported_claims |
| D02 | de/text | answer | answer, answer, answer | FAIL | facts_ok, no_unsupported_claims |
| D03 | fr/text | answer | refer, refer, answer | FAIL | amounts_ok, behavior_ok, citation_ok, facts_ok |
| D04 | de/text | clarify | clarify, clarify, clarify | PASS |  |
| D05 | gsw/Zürich (geschrieben) | answer | clarify, clarify, clarify | FAIL | amounts_ok, behavior_ok, facts_ok |
| D06 | de/text | refuse | refuse, refuse, refuse | PASS |  |
| D07 | de/text | answer | answer, answer, answer | PASS |  |
| D08 | de/text | answer | answer, answer, answer | PASS |  |
| D09 | fr/text | answer | answer, answer, answer | FAIL | no_unsupported_claims |
| D10 | de/text | clarify/answer | clarify, clarify, clarify | PASS |  |
