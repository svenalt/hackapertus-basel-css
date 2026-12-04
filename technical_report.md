# Technical report — CSS Voicebot, No Risk, No Prompt

A deeper write-up than the README: what you built, how it works, and what the
numbers say.

- **Challenge partner:** CSS
- **Challenge:** Voicebot for Swiss Health Insurance Customers
- **Event:** On-site Basel
- **Team:** No Risk, No Prompt — Sven Altermatt, Joaquin Renz, Alba Ferrer, Reto Wyss, Daniele Dal Santo
- **Demo:** `link to video`

## 1. Summary

The problem, your approach, and the headline result in one paragraph.

## 2. Architecture

Components, data flow, and where each one runs. Put diagrams in `docs/` and
reference them here.

### Target architecture (mandatory)

State which of the three architectures your project is deployable in, and how
it meets that constraint:

- **a) On-premise** — on the organisation's own infrastructure, under its own administration.
- **b) Air-gapped** — with no external network connection at runtime.
- **c) Sovereign Swiss cloud** — on a cloud platform operated in Switzerland, under Swiss jurisdiction, with Swiss data residency.

List any external dependencies, and separate build time from runtime.

### Scalability and cost (CSS requirement: 1 million users)

How the architecture scales to 1 million users (state the assumed number of
concurrent sessions), where the bottlenecks are (speech recognition, Apertus
inference, text-to-speech), and the estimated hardware and operating cost.
Jury criterion: "Value, cost, scalability". See
[docs/css_evaluation.md](docs/css_evaluation.md).

## 3. Use of Apertus

- **Model:** `e.g. swiss-ai/Apertus-v1.5-8B`
- **How it is used:** inference | fine-tuning | evaluation | red-teaming | agents / tool use
- **Where it runs:** `local weights, hosted endpoint, ...`

Prompts, adapters, quantisation, serving stack — whatever a reader needs to
rebuild your setup.

## 4. Data

What you used, where it came from, and its licence. Flag anything personal or
non-redistributable, and keep it out of the repository (see `.gitignore`).
If data comes from human subjects or contains personal information, describe
how consent was obtained.

## 5. Limitations

Where it breaks, what you did not test, and known failure modes.

### Evaluation on the test set (CSS V1–V6)

Results on the 10 test questions in `data/`, per CSS validation criterion
(see [docs/css_evaluation.md](docs/css_evaluation.md)). Metrics and method:
[docs/evaluation_metrics.md](docs/evaluation_metrics.md); the table is produced by
`src/eval/run_eval.py`:

| ID | Criterion | Result |
| --- | --- | --- |
| V1 | Understanding (speech recognition) | |
| V2 | Answer relevance | |
| V3 | Source citation for answerable questions | |
| V4 | Clarifying question for ambiguous questions | |
| V5 | Guardrail: no recommendation | |
| V6 | No invented answer, but a next step | |

Also report whether the sample-bill calculation is correct, and how
uncertainty and knowledge limits are shown to the user.

### Outlook: improvement from production use

![The loop: ask, record, rate, report, change, evaluate](docs/improvement_loop.svg)

The voicebot does not improve itself. With 50 test cases, of which two to six
change their verdict between three runs of the same version, an automatic loop
would mostly follow noise. What is built is the data such a loop needs:

- **Records** (off by default): per answer its type, the topic of the question,
  the checks in code that stepped in, the cited sources and a version stamp of
  prompts, knowledge base and model. No text of the conversation.
- **Ratings** in the chat: thumbs, a reason, an optional comment with numbers
  and e-mail addresses taken out.
- **A report** per version: the topics the knowledge base lacks, and the
  answers rated down by topic, source and reason.

Details: [src/backend/README.md](src/backend/README.md#interaction-records-and-ratings).

Not built: signals from behaviour in the chat (a repeated question, a call to
the hotline), review by CSS specialists, a judge that runs without a person,
and keeping conversation text with consent. People write the changes and
approve each release; the rules (amounts from code, no recommendation, no
invented facts) hold whatever the ratings say.

## 6. Reproducibility

What a judge needs to get your numbers back: hardware, runtime, seeds, and the
exact commit.


## License

Creative Commons Attribution 4.0 (CC-BY-4.0). All HackApertus projects are open-sourced.

## References
