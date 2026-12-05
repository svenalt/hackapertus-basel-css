# Ideas for later

Not developed yet.

- **Hand over when the user seems frustrated.** If the conversation shows frustration
  (repeated questions, irritated wording, tone of voice), the assistant offers to book an
  appointment or to call a human, e.g. the customer service center.
- **Build the container images in CI.** A workflow (GitHub Actions, or GitLab CI on a
  GitLab mirror) that builds the `api`, `stt` and `frontend` images from their folders on
  every push and publishes them to a container registry (ghcr.io or the GitLab registry),
  tagged with the commit SHA and `latest` on main.
- **Improve the voicebot from its use.** The data is collected (answer records and
  ratings, `src/backend/README.md`, "Interaction records and ratings";
  `docs/improvement_loop.svg`). Still open, in this order:
  1. Decide with CSS what may be kept: level 3 (question and answer of a conversation the
     person agrees to share, personal data taken out) is what new test cases and knowledge
     base entries would be written from.
  2. More signals than the thumbs: a question asked again, a conversation broken off, a
     tap on the hotline link after an answer.
  3. Review of the answers rated down by CSS specialists; their verdicts become test
     cases in `src/eval/`.
  4. A judge that needs no person, checked against those verdicts, and a set of test
     cases that is held back. Only then: a model proposes a knowledge base entry or a
     prompt change for a failed case, the evaluation runs, and a person approves it.
- **Dark mode.** A setting in the settings page (light, dark, as the device), stored on
  the device. Needs a dark version of every page first: today the colours are fixed
  (`color-scheme: light`, white and navy written into the styles).
- Enhance the examples with generation?
- **Documents from CSS for real.** "My documents" already tells what CSS sent
  (`origin` `insurer`) from what the user sent, but only the mock statements are from
  CSS. Next: receive the user's real statements and letters from CSS's systems, mark the
  ones not opened or asked about yet, and let the voicebot point to a new one ("Your
  statement of 20.11 arrived: shall I explain it?").
- **Several documents per question.** Today `/ask` reads one `document` and the frontend
  sends only the first attachment. Decided so far:
  - `/ask` accepts the `document` form field more than once; one document keeps working
    as now (curl examples, evaluation).
  - No limit on the number of files: the chat drops its `MAX_FILES = 5` and keeps 15 MB
    per file; the backend keeps 30 MB per document; nginx goes from 16 MB to 200 MB per
    request. The frontend sends every attachment.
  - Two paths in `pipeline.py`: one document goes through today's code unchanged (the
    evaluation only has single-document cases, in the capabilities suite); two or more go
    through a new path:
    1. Per document, in parallel: read, classify (bill, statement of benefits, other),
       and extract its amounts, treatment date and insured person.
    2. Combine: a bill settled by a statement counts once (the statement wins); group by
       person and calendar year; calculate the bills in date order with `calculator.py`,
       carrying over the deductible and copay already used, so the per-bill breakdown and
       the total agree (adding up per-bill results calculated separately counts the
       deductible several times: deductible 300, two bills of 200 gives 400 instead of 310).
    3. Answer: each document, then the total per person and year.

  Open questions:
  - The number extraction is one model call that mixes document fields (`rechnung_chf`)
    with the person's state (`franchise_chf`, `franchise_bereits_angerechnet_chf`,
    `selbstbehalt_bereits_bezahlt_chf`, `kind`). How to split it: document amounts per
    document first, then the person's words once, with what the person says overriding
    the documents?
  - Statements print the year's state ("Franchise … CHF 1'200.00 von CHF 2'500.00
    ausgeschöpft"). With several statements, take the newest? A statement is already the
    insurer's calculation: add statements as they are, and use their state as the starting
    point for unsettled bills.
  - How to recognise that a bill and a statement are about the same treatment (date,
    provider, amount, number)?
  - Different people (the two samples in `data/` are Anna and Lea) and different years
    must not be added up: what does the answer say then?
  - Which test cases to add, since the evaluation has none with several documents.
  - Where the limits stay: the agreed 200 MB in nginx, and whether the backend needs a
    total or count limit after all (each photo is one reading call to a model).
