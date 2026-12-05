# Pitch deck

The pitch deck of the submission (English, 10 slides, 16:9) is a page. It is written in two
forms:

- [`../pitch_deck_en.pdf`](../pitch_deck_en.pdf), the file for the submission.
- [`../pitch_deck_en.html`](../pitch_deck_en.html), the deck to present from: one file that
  opens in a browser by itself. The parts of a slide come in one after the other, and the
  phones on slides 1, 3 and 4 play recordings of the real app.

The pitch lasts 7 minutes, so a slide carries one statement and few words. What is said is
in the speaker notes.

## Files

| File | What it does |
| --- | --- |
| `content.js` | Every word on the slides, the speaker notes and the source of each number |
| `deck.html` | The slides as a page: the look, one layout per slide, and how a slide builds up when presented |
| `render.mjs` | Checks the page and writes the PDF, the page to present from, a picture of each slide and the notes |
| `clips.mjs` | Cuts a recording of the real app into the clips (`clips/`) and stills (`img/`) of the phones |
| `clips/`, `img/` | What the phones show: a clip when presented, a still in the PDF |
| `fonts/` | Nunito Sans (SIL Open Font License), so the page needs no network |

`build/` and `node_modules/` are not in git.

## Build

Needs Node 18 or newer and Google Chrome.

```bash
npm install
node render.mjs          # ../pitch_deck_en.pdf, ../pitch_deck_en.html, build/slide-01.png …, build/notes.pdf
node render.mjs check    # only the checks and the pictures
```

The pages of the PDF are pictures of the slides (3840 × 2160), so its text cannot be
selected. Printed directly, the soft shadows of the cards become grey boxes in the PDF view
of macOS (Preview, Quick Look). To check what Preview shows, draw the first page with
`sips -s format png ../pitch_deck_en.pdf --out page1.png`.

`render.mjs` stops when a font is missing, a character is not in the font or something
reaches over the edge of a slide. It prints the words each slide carries next to its
headline (labels of a chart are not counted) and marks a slide with more than 25.
`CHROME_PATH` points it at another Chrome.

`../pitch_deck_en.html` is `deck.html` with `content.js`, the fonts, the stills and the clips
written into it. After writing it, `render.mjs` opens it and stops when it loads anything
from elsewhere, a clip does not play or a slide does not come.

## Present

Open `../pitch_deck_en.html` in a browser (or `deck.html`, which needs the files next to it).

| Key | What it does |
| --- | --- |
| → Space PageDown, or a click | Next slide |
| ← PageUp | Previous slide |
| F | Full screen |
| N | Every slide with its speaker notes and sources (`?notes`); `build/notes.pdf` is the same for printing |

A phone starts its clip a second after its slide comes. A click on the phone plays it again.
Slide 4 plays the answers to its three questions one after the other and marks the question
that is answered; a click on a question plays its answer. The clips have no sound. The wait
for an answer is cut out of them (`WAIT` in `clips.mjs` keeps its first second): a clip shows
how the app is used, not how long an answer takes.

## The recordings of the app

The clips and stills are cut from a take of the call that `../video/shots.mjs` records
against the running app (see [`../video/README.md`](../video/README.md)):

```bash
node clips.mjs                  # from ../video/build/takes/call
node clips.mjs <directory>      # from another take of the call
node render.mjs
```

| Clip | Slide | What it shows |
| --- | --- | --- |
| `app-start` | 1 | From the home screen of myCSS to the assistant that listens |
| `app-calculation` | 3 | The second question of the call (the bill of CHF 1’000) and its answer |
| `app-no-recommendation`, `app-medical`, `app-handover` | 4 | Questions 3 to 5 and their answers |

`clips.mjs` stops when an answer is not what its slide says: the bill must name CHF 370, 300,
70 and 630, the question about the deductible must be refused, the fever must lead to the
medical advice line, the braces to customer service, and every answer must be in English.
The model's answers differ between takes, and a wrong one must not get onto a slide. Record
the call again then. The app answers in German when the backend runs with `UI_LANGUAGE=de`:
record with `UI_LANGUAGE=en` or without it.

## Changing it

- **A text, a number or a note**: edit `content.js`, run `node render.mjs`. A line break in a
  headline is `\n`.
- **What a phone shows**: record the call again and run `node clips.mjs` (above). Which clips a
  phone plays is `clips` of its slide in `content.js`.
- **How a slide builds up**: the styles below "Presented, a slide builds up" in `deck.html`.
- **The look**: the styles at the top of `deck.html`. It follows the CSS web identity:
  headlines light in `#00327D`, text in `#4D70A4`, a warm grey ground, white cards with 8 px
  corners and a soft shadow, pills, the brand gradient on the first and the last slide. Museo
  Sans, the CSS typeface, needs a licence, so the page uses Nunito Sans like the app.

## Where the numbers come from

Each slide names its sources in `content.js` (`sources`), shown in the notes view.

- Slides 6 to 8 (speech recognition, method, results by criterion) take over slides 5 to 7
  of the team's evaluation deck.
- **Open:** the results on slide 8 are those of "Voicebot v2.7" in that deck. This run is
  not in `src/eval/history.csv` yet, and `technical_report.md` names 10 of 12 for the run of
  5 December. Deck and report must name the same number before the submission.
- The 40 GPUs on slide 9 are the estimate in `technical_report.md` (Scalability and cost),
  not a load test.
