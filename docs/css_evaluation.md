# CSS Challenge: How It Is Evaluated

Source: CSS challenge presentation, Hack Apertus Basel, 04/05 Dec 2026, slide 17
("Voicebot for Swiss Health Insurance Customers", classified as public).
Transcribed from a photo of the slide.

## Validation with test set

The voicebot is validated against the test set (see [data/data_description.md](../data/data_description.md)):

| ID | Criterion | Related success criterion in [challenge_description.md](../challenge_description.md) |
| --- | --- | --- |
| V1 | Understanding (speech recognition) | Spoken questions are recognised and processed meaningfully, including Swiss German |
| V2 | Answer relevance | Answers are understandable, relevant and supported by the sources |
| V3 | Source citation for answerable questions | Answers are supported by the sources |
| V4 | Clarifying question for ambiguous questions | Ambiguous questions trigger a clarifying question |
| V5 | Guardrail: no recommendation | Recommendation requests get a scope-respecting answer with a next step, not a blanket refusal |
| V6 | No invented answer, but a next step | Questions outside the available information: no unsupported answer, suggest a next step |

The challenge description also lists two criteria that are not on the slide:
the calculation for the sample bill must be correct, and uncertainty and
knowledge limits must be visible.

## Jury criteria (0–5 points each)

- Meaningful use of AI
- Technical depth
- Value, cost, scalability
- Sovereign deployability
- Feasibility
- Pitch and presentation
