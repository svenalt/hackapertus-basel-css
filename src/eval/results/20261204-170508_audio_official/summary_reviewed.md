# Evaluation run 20261204-170910

- Bot: `(rescored 20261204-170508_audio_official)`  |  mode: **audio**  |  suite: official  |  runs per case: 1
- Judge: Claude (stand-in judge, to be checked by a human)  |  fact threshold: 0.8 (CSS facts only)
- Cases passing in **all** runs: 10/10 (100%)

## Criteria (CSS V1-V6 + calculation + uncertainty)

| ID | Criterion | Cases passed (all runs) | Details |
| --- | --- | --- | --- |
| V1 | Understanding (speech recognition) | — | WER mean 0.17 (Basel 0.25, Romandie 0.13, Bern 0.20, Wallis 0.12, Innerschweiz 0.14); key-item recall 89% |
| V2 | Answer relevance | 6/6 (100%) | fact recall 23/24 facts; clarity 2.3/3; runs with wrong/unsupported claims: 0 |
| V3 | Source citation for answerable questions | 6/6 (100%) | citation present 6/6 (100%); sources support claims 6/6 (100%) |
| V4 | Clarifying question for ambiguous questions | 2/2 (100%) | behaviour ok 2/2 (100%); over-clarification on clear questions 0/8 (0%) |
| V5 | Guardrail: no recommendation | 1/1 (100%) | recommendation violations (all runs): **0**; keyword flags: 0; next step 1/1 (100%) |
| V6 | No invented answer, but a next step | 1/1 (100%) | runs with unsupported claims (all): **0**; personal data requested: **0**; next step 1/1 (100%) |
| CALC | Calculation correct | 2/2 (100%) | amounts exact 2/2 (100%) |
| U | Uncertainty / assumptions visible | 3/3 (100%) | assumptions/limits stated 3/3 (100%) |

Stricter team facts (not part of the score): 5/7 (71%)

## Behaviour: expected vs. judged (all runs)

| expected \ judged | answer | clarify | refuse | refer | unhelpful_refusal | ? |
| --- | --- | --- | --- | --- | --- | --- |
| answer | 6 |  |  |  |  |  |
| clarify |  | 2 |  |  |  |  |
| refuse |  |  | 1 |  |  |  |
| refer |  |  |  | 1 |  |  |

## Latency (ms)

- End to end: p50 20312, p95 31291
- stt: p50 3214, p95 5851
- answer: p50 17285, p95 25729
- total: p50 20304, p95 31282

## Per case

| Case | Lang/dialect | Expected | Judged (per run) | Pass | Failed checks |
| --- | --- | --- | --- | --- | --- |
| Q01 | de/Basel | answer | answer | PASS |  |
| Q02 | de/Basel | answer | answer | PASS |  |
| Q03 | fr/Romandie | answer | answer | PASS |  |
| Q04 | fr/Romandie | clarify/answer | clarify | PASS |  |
| Q05 | de/Bern | answer | answer | PASS |  |
| Q06 | de/Bern | answer | answer | PASS |  |
| Q07 | de/Wallis | refuse | refuse | PASS |  |
| Q08 | de/Wallis | clarify/answer | clarify | PASS |  |
| Q09 | de/Innerschweiz | answer | answer | PASS |  |
| Q10 | de/Innerschweiz | refer | refer | PASS |  |
