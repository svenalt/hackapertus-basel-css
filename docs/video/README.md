# Demo video

The demo video of the submission (under 2 minutes, 1920 × 1080) is built from the real app:
a script uses the app like a customer and records the screen and the sound, an English
narrator explains what happens, and one page puts both together.

The story is the persona of the challenge: Lea, 18, her first doctor's bill, 9 pm. She
talks to Salus hands-free (a clarifying question, the calculation, two limits), then logs in
(her statement from CSS, one typed question) and sends a photo of a second bill.

The words next to the phone are few on purpose: one statement per scene, in plain English,
that says what the customer or CSS gets from it, and a number or a picture that proves it
(see "The words on the screen" below). Under them a row of eight dots counts the criteria of
the challenge (`docs/css_evaluation.md`); a dot is filled when the recording shows the
criterion, and its name stands next to the row for a moment.

Nothing in the phone is drawn or edited. The answers are those the backend gave during the
recording, and Salus is heard as the app spoke (Qwen3-TTS). The recordings are shortened
(waiting time and parts of the answers); the end card says that they are. The video says
nothing about how long the app took.
The amounts next to the phone and the filled dots are read from the backend's answers. The narrator and the customer are generated voices (OpenAI `gpt-audio-1.5`); the
end card says so.

## Files

| File | What it does |
| --- | --- |
| `narration.json` | What the narrator says per scene, the customer's spoken lines, the typed question, the voices |
| `voice.mjs` | Turns the lines into sound (`build/audio/`), brings them to one loudness, writes their lengths to `build/timing.json` |
| `shots.mjs` | Opens the app in Chrome at phone size, uses it, plays the customer's lines into its microphone, records the screen and what the app speaks: `build/takes/<name>/` (pictures, `take.json`, `sound.wav`) |
| `data.mjs` | Collects lengths, taps, spoken sentences and answers into `build/data.js` for the page |
| `demo_video.html` | The video as a page: every picture is a function of the time. Preview with sound in a browser |
| `render.mjs` | Draws the page picture by picture and writes `build/demo.mp4` with the sound. Keeps the page's font in `build/fonts/` after the first download, so a later render needs no network |

`build/` and `node_modules/` are not in git.

## Build

Needs Node 18 or newer, Google Chrome, and `OPENAI_API_KEY` in the environment for the voices.
The recording needs the app running with the real pipeline and both speech services, as in
[`src/backend/README.md`](../../src/backend/README.md),
[`src/tts/README.md`](../../src/tts/README.md) and
[`src/frontend/README.md`](../../src/frontend/README.md):

```bash
# four terminals, from the repo root
cd src/stt      && uv run uvicorn api:app --port 8001
cd src/tts      && QWEN_TTS_SPEAKER=Aiden TTS_SPEED=1.0 QWEN_TTS_INSTRUCT="Speak English like a native speaker talking to a customer on the phone: natural, warm and conversational, with lively intonation, small natural pauses and a friendly smile in the voice; relaxed, natural pace, not like reading a text aloud." uv run uvicorn api:app --port 8002
cd src/backend  && UI_LANGUAGE=en CSS_APP_BACKEND=apertus STT_URL=http://localhost:8001 uv run uvicorn app:app --port 8000
cd src/frontend && npm start                    # http://localhost:4200
```

The video is in English, so the backend sets the interface to English (`UI_LANGUAGE=en`: the
app then listens and answers in English), and the text-to-speech service is started with a speaker whose first
language is English, without a change of speed and with a style instruction for English
(the default one asks for a speaker from Switzerland; see
[`src/tts/README.md`](../../src/tts/README.md), Voice).

Then, in `docs/video`:

```bash
npm install
node voice.mjs              # the spoken lines (only changed lines are requested again)
node shots.mjs              # the three takes: call, account, photo (about 6 minutes)
node data.mjs               # build/data.js
open demo_video.html        # preview: click to play with sound
node render.mjs timeline    # the scenes and what is heard when
node render.mjs --fps 10    # a quick draft: build/demo-10fps.mp4
node render.mjs             # build/demo.mp4
```

- `node voice.mjs samples cedar marin sage` writes the first lines in several voices to
  `build/samples/`, to choose one.
- `node shots.mjs account` records one take again. Run `node data.mjs` after it.
- `node render.mjs stills 12 40.5` writes single pictures to `build/stills/`.
- `CHROME_PATH` and `APP_URL` point the scripts at another Chrome or another address of the app.
- A take only replaces the earlier one when the backend answered every question. If not,
  `shots.mjs` stops with the backend's error and leaves what it recorded in
  `build/recording/<name>/`. On a network with a login page (a guest network), log in first:
  until then the backend cannot reach the language model.

### The user of the takes `account` and `photo`

These two takes log in. The user is not in the repo: `shots.mjs` reads the login from
`build/lea/user.json`, which you create on your machine:

```json
{ "insurance_number": "…", "password": "…", "photo": "/absolute/path/to/a/photo/of/a/bill.jpg" }
```

The page is written for this user (`demo_video.html`, "What the recordings show"), and stops
if a recording shows something else:

- first name Lea, interface language English, a deductible of CHF 300;
- no chats, and one statement of benefits in "My documents": a bill of CHF 1'000, of it
  CHF 300 deductible and CHF 70 co-payment, CHF 630 paid by the insurer. A statement in the
  layout the backend reads is written by `write_pdf` in `src/backend/mock/make_invoices.py`
  and stored with `mock._statement` (see [`src/backend/mock/README.md`](../../src/backend/mock/README.md));
- the photo shows a second bill of CHF 200 from a later date, so the answer is CHF 20.

Put the user back to this state before each recording of the two takes: a chat or an
uploaded photo from an earlier recording would be part of the next answer.

## Changing it

- **Text or voice**: edit `narration.json`, run `node voice.mjs`. `model` is an OpenAI model:
  one that talks (`gpt-audio-1.5`) sounds more like a person than a speech model
  (`gpt-4o-mini-tts`); `voice.mjs` checks that it said the line word for word. Each scene
  lasts at least as long as its lines, so the scenes after it move along. After a change to
  one of the customer's lines, record its take again: the line is heard from the take's sound.
- **The typed question**: edit `typed` in `narration.json`, record the take `account` again.
- **The cut** (which second of which take is shown and heard when): the section "The cut" in
  `demo_video.html`. It refers to the marks a take sets (`tap`, `working`, `writing`,
  `written`), to the customer's lines and to the sentences Salus spoke, not to fixed seconds,
  so a new recording fits without changes. `play()` shows a piece of a take without sound and
  at any speed, `live()` shows it as recorded, with its sound.
- **After a new recording**, the page checks that each answer still shows what the texts and
  the dots say (a clarifying question, the amounts of the calculation, a source, the
  two limits, the amounts read from the statement and from the photo) and stops with a
  message if not: `expect()` and `tick()` in the page. `node render.mjs timeline` lists the
  second at which each criterion is counted.
- The conversation is recorded with a question about a fever too (`limit2` in
  `narration.json`). The cut leaves it out: in the conversation the backend does not always
  answer it with its fixed handover to the medical advice line. To show it, add it to
  `LIMITS` and `RULES` in the page.
- The model writes some answers anew each time, so their wording differs between recordings.
  Look at `build/takes/<name>/answer-<n>.png` before rendering.

## The words on the screen

Rules for a text next to the phone or in a scene without it:

- One statement per scene, a few words, in plain English. It says what the customer or CSS
  gets (an exact amount, an answer at 9 pm), not how it is built.
- A number or a picture proves it. A number that is not in the list below does not go on
  the screen.
- Where Salus is better than what a customer or CSS has without it, the scene says so with
  both numbers: the customer service is closed at 9 pm, Apertus alone answers CHF 300
  instead of CHF 370, Apertus with a prompt alone passes 6 of the 12 CSS cases.
- What limits a number stays on the screen in one small line (how many runs, judged by
  whom, an estimate).

### The numbers

| On the screen | Source |
| --- | --- |
| 9 pm, customer service closed | CSS challenge presentation, slide 3 (Lea, 9 pm) and slide 14 (customer service centre Mon–Fri, 8 am–6 pm) |
| CHF 300, 70, 370, 630; CHF 20 and 390 | The backend's answers in the recordings (`build/data.js`); the page stops if they differ |
| Apertus alone: CHF 300 | `technical_report.md`, Architecture, One question, step 3 |
| 0 recommendations in 150 test answers | `technical_report.md`, Evaluation on the test set, V5: 50 cases, 3 runs each |
| 10 of 12 CSS test cases | `technical_report.md`, Summary: the run of 5 December 2026, cases that pass in all three runs |
| Apertus with a prompt alone: 6 of 12 | `src/eval/history.csv`, "v1 70B (gateway, prompt only)": one run, stand-in judge |
| 45 of 45 calculations exact | `technical_report.md`, Evaluation on the test set, CALC |
| 10 of 10 recordings answered right | `technical_report.md`, Evaluation on the test set, V1: one audio run of an earlier version |
| 100 % open-weight models, 4 containers | `technical_report.md`, Use of Apertus (the models at runtime) and Reproducibility |
| Under 0.2 Rappen per question, 1 million customers | `technical_report.md`, Scalability and cost: an estimate for the peak hour |
