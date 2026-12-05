# Ideas for later

Not developed yet.

- **Hand over when the user seems frustrated.** If the conversation shows frustration
  (repeated questions, irritated wording, tone of voice), the assistant offers to book an
  appointment or to call a human, e.g. the customer service center.
- **Build the container images in CI.** A workflow (GitHub Actions, or GitLab CI on a
  GitLab mirror) that builds the `api`, `stt`, `tts` and `frontend` images from their folders on
  every push and publishes them to a container registry (ghcr.io or the GitLab registry),
  tagged with the commit SHA and `latest` on main.
- **Improve the voicebot from its use.** The data is collected (answer records, ratings
  and, when the person agrees with a rating down, the question and the answer of that
  turn with personal data taken out; `src/backend/README.md`, "Interaction records and
  ratings"; `docs/improvement_loop.svg`). Still open, in this order:
  1. Decide with CSS whether shared turns may be kept and for how long, and let a person
     take a shared turn back. They are what new test cases and knowledge base entries are
     written from.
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
- **Backend address for the iOS and Android apps.** `API_URL`
  (`src/frontend/src/app/shared/api-url.ts`) is empty, and neither
  `app.config.ts` nor `capacitor.config.ts` sets it, so in the native apps `/ask`,
  `/feedback` (and, with the voice call, `/ask/stream` and `/speak`) go to the app's own
  bundle, where no backend answers. Needs a configurable base URL for native builds
  (and `/speak` on the TTS service, which the web app reaches through nginx). CORS is
  already configurable (`CORS_ORIGINS` in the backend and the TTS service), but
  `.env.example` sets it empty, which allows no origin: set it to the app's origins
  (`capacitor://localhost` on iOS, `https://localhost` on Android, Capacitor's defaults).
- Enhance the examples with generation?
- **Documents from CSS for real.** "My documents" already tells what CSS sent
  (`origin` `insurer`) from what the user sent, but only the mock statements are from
  CSS. Next: receive the user's real statements and letters from CSS's systems, mark the
  ones not opened or asked about yet, and let the voicebot point to a new one ("Your
  statement of 20.11 arrived: shall I explain it?").
- **Several documents per question.** Done: `/ask` takes up to 10 documents
  (`MAX_DOCUMENTS`), reads them in parallel, stores them with the question, and the
  answer is about all of them: each is read on its own, `combine.py` calculates them
  together and code writes the text (`src/backend/README.md`, Several documents).
  What is still missing:
  - Bills are calculated in the order they were sent, after the newest statement:
    their treatment date is not read. Reading it (a date field in the number
    extraction, or in code for known layouts) would order them and check the year.
  - Who a bill is for is not read either: only statements of different people or
    years are kept apart. A bill of another family member is added to the year of
    the statements' person.
  - Several people in one question ("my statement and my daughter's"): an answer per
    person and year instead of none.
  - What the person says about the year (deductible already used) is only taken when
    there is no statement; with one, the statement's state counts.
  - A bill is matched to its statement only by an equal total; date, provider and
    number would catch a statement that settles only part of a bill.
  - The evaluation has no test cases with several documents: questions over two or
    three of the mock statements, a bill plus its statement, and two people.
