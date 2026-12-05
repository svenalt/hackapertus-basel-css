# Voicebot API

One HTTP endpoint for questions as text or audio. Speech recognition and answer
generation live in [pipeline.py](pipeline.py); the request fields below and the
response shapes in [schemas.py](schemas.py) are the contract for the frontend.

## Run

Locally (reads `.env` at the repo root):

```bash
cd src/backend
uv run uvicorn app:app --reload --port 8000
uv run pytest
```

The whole voicebot (frontend, this API, speech-to-text) starts with one command from
the repo root, then runs at http://localhost:8080 (see `docker-compose.yml`):

```bash
docker compose up --build
```

Without a `.env`, the API answers from the demo script. With `STT_BACKEND=local`
(the default), the first spoken question downloads the Whisper model into the
`whisper-models` volume; `STT_BACKEND=hf` with `HF_TOKEN` avoids that. The image
includes the `claude` extra (about 1.6 GB in all), but in a container
`CSS_APP_BACKEND=claude` needs `ANTHROPIC_API_KEY` in `.env`: a Claude Code login on the
host does not reach it. Without that key, the API in the container (marked by
`CSS_APP_IN_CONTAINER`, set in the Dockerfile) uses `apertus` when `LLM_API_KEY` is set,
else `dummy`, and logs a warning.

The app is also served over HTTPS at https://localhost:8443, with a self-signed
certificate that the frontend container creates when it starts. By default the ports 8080,
8443 and 8000 are open only on this computer. To reach the app from other devices on the
network, set `BIND_ADDRESS=0.0.0.0` in `.env`. On a phone on the same Wi-Fi, open
`https://<computer's IP>:8443` and accept the certificate warning once: browsers allow the
microphone only over HTTPS (or on `localhost`), so on plain `http://…:8080` it is blocked.
To use your own certificate instead (for example one from `mkcert` that the phone trusts),
mount a folder with `cert.pem` and `key.pem` at `/etc/nginx/certs` in the `frontend`
service.

This API alone as a container, the same image for laptop, Swiss cloud VM, Kubernetes or on-premises:

```bash
cd src/backend
docker build -t voicebot-api .
docker run --rm -p 8000:8000 --env-file ../../.env voicebot-api
```

In a container, `localhost` is the container itself. To reach the STT service on
the host, set `STT_URL=http://host.docker.internal:8001`.

### Users, stored chats and mock data

Logged-in users' chats and documents are stored in SQLite (`models.py`, `db.py`), in
`storage/` next to the code or, in Docker, in the `api-storage` volume. The tables are
created when the API first uses the database.

The account endpoints (`auth.py`); all but registration and login need
`Authorization: Bearer <token>`:

| Endpoint | What it does |
| --- | --- |
| `POST /auth/register` | New account (JSON: insurance number, name, email, language, password); 409 when the number or email is taken |
| `POST /auth/login` | OAuth2 password form, `username` = insurance number; returns the token and the user |
| `GET /me` | The logged-in user |
| `PATCH /me` | Changes `email` or `preferred_language` (JSON, each optional); 409 when the email belongs to another account. Name and insurance number cannot be changed |
| `POST /me/password` | JSON `current_password`, `new_password` (at least 8 characters); 403 when the current one is wrong. The login stays valid |
| `GET /chats`, `GET /chats/{id}/messages`, `DELETE /chats/{id}` | The user's stored chats (`history.py`) |
| `GET /documents`, `GET /documents/{id}/file` | The user's documents, the newest first: `origin` is `insurer` for one CSS sent them (the mock statements) and `upload` for one they sent in a chat; `chat_id` and `chat_title` name the latest chat that asked about it |

Then five mock users are added, each with past chats and 2 to 5 synthetic statements of
benefits, so the account pages have something to show. A user that is already there is
left as it is. Set `NO_MOCK_DB=1` to leave them out, and always on an installation that
real people use, since the passwords are public. Their logins, and the scripts that add a
user or write the statements, are in [mock/README.md](mock/README.md).

### Choosing what answers: `CSS_APP_BACKEND`

| Value | Answers with | Needs |
| --- | --- | --- |
| `dummy` (default) | The scripted demo conversation in [demo.py](demo.py): a script question gets its answer, any other question a fallback text. Audio is not transcribed: the n-th spoken question counts as the n-th script question. A document is not read: the answer says it arrived | Nothing |
| `apertus` | Apertus through the gateway, as described below | `LLM_BASE_URL`, `LLM_API_KEY`; `STT_URL` for audio |
| `claude` | Claude through the [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/overview), with the same prompts, knowledge base and calculator. For development and comparison only: the submission answers with Apertus, and questions are sent to Anthropic | The `claude` extra; `ANTHROPIC_API_KEY`, or outside Docker a Claude Code login; `CLAUDE_MODEL` (default `claude-opus-5-5`); `STT_URL` for audio |

An unknown value stops the API at startup. With `claude`, start the API with the extra:

```bash
CSS_APP_BACKEND=claude uv run --extra claude uvicorn app:app --reload --port 8000
```

## `POST /ask`

Form fields (`multipart/form-data`; send exactly one of `text` or `audio`, or only documents):

| Field | Required | Meaning |
| --- | --- | --- |
| `text` | one of the two | The question as text, max. 2000 characters |
| `audio` | one of the two | Audio file in any format PyAV can decode (wav, mp3, webm/opus, mp4), max. 15 MB |
| `language` | yes | `de`, `fr`, `it` or `en`: the user's app language. Speech recognition expects this language and gets its vocabulary prompt. The answer comes in the language of the question; the app language decides when the question does not show it ("300") |
| `session_id` | no | Random id per conversation, e.g. `crypto.randomUUID()`, max. 100 characters. Only ties the log lines of a conversation together; it identifies no person and nothing is stored under it |
| `history` | no | The earlier turns of the conversation as a JSON array, oldest first: `[{"role": "user", "text": "..."}, {"role": "assistant", "text": "..."}]`. Each text max. 2000 characters; the latest 10 turns are used |
| `document` | no | A PDF, a Word document (.docx) or a photo (JPEG, PNG, HEIC/HEIF, DNG, WebP) the question is about, such as a bill, max. 30 MB. Can come several times, together with `document_id` at most 10 per question (`MAX_DOCUMENTS`); the answer is about all of them (see [Several documents](#several-documents)). Without `text` and `audio`, the documents answer the question before, when the voicebot replied that a document was missing (`guardrails` `missing_document`); otherwise they are explained (`prompts.question_for_documents`) |
| `chat_id` | no | Logged in: the stored chat to continue, max. 100 characters; a new id starts a chat. The earlier turns then come from the chat, not from `history` |
| `document_id` | no | Logged in: one of the user's documents (`GET /documents`) the question is about; can come several times, and along with `document` (the stored ones count first). The text read when it arrived is used again and the document is not stored twice; another user's id answers 404, without a login 401 |

Header `X-API-Key` is required when `API_KEY` is set.

```bash
curl -F language=de -F text="Was ist der Unterschied zwischen Franchise und Selbstbehalt?" http://localhost:8000/ask
curl -F language=de -F audio=@../../data/01_basel_frage01.wav http://localhost:8000/ask
curl -F language=de -F text="Was muss ich davon selber zahlen?" -F document=@rechnung.pdf http://localhost:8000/ask
```

```json
{
  "turn_id": "3f600253-04d2-45d6-ae88-c4553a3c879c",
  "input_type": "audio",
  "transcript": {"text": "Guten Tag, ich rufe an, weil ...", "language": "de"},
  "question": "Guten Tag, ich rufe an, weil ...",
  "answer": {
    "text": "...",
    "type": "answer",
    "language": "de",
    "sources": [{"id": "selbstbehalt", "title": "...", "topic": "...", "publisher": "Bundesamt für Gesundheit",
                 "url": "https://...", "excerpt": "..."}],
    "uncertainty": "...",
    "next_step": null,
    "calculation": null,
    "guardrails": [],
    "topic": "kostenbeteiligung"
  },
  "timings": {"stt_seconds": 4.2, "answer_seconds": 3.1, "total_seconds": 7.3}
}
```

`answer.type` is one of `answer`, `clarify`, `refuse` (no personal
recommendation, but factors and a next step) or `refer` (handover), matching the
expected behaviours in [data/data_description.md](../../data/data_description.md).

`transcript` is `null` for a text question. `answer.language` is the language of
the answer text, which can differ from the app language. `answer.calculation` is
set when the answer works through a bill: the amounts come from
[calculator.py](calculator.py), not from the language model. The text of such
an answer is the calculation steps from [explanation.py](explanation.py), and
`answer.uncertainty` is the sentence on what the calculation assumes.

`answer.sources` are the knowledge base entries the answer rests on, three at
most. `id` is the file name of the entry in [kb/](kb/) without `.md`; the
evaluation compares it with the entries each test case requires. `url` is the
page in the language of the answer, `publisher` who publishes that page, named
in that language ("Bundesamt für Gesundheit", "CSS"), and `topic` the title of
the entry in German. The app links each page below the answer, with the
publisher as the text of the link. An answer of type `answer` also names its
publishers in its last sentence, written by code: "Quellen: Bundesamt für
Gesundheit und CSS."

`answer.guardrails` names each check in code that changed what the model
wrote, in the order the checks stepped in: `missing_document`,
`impossible_deductible`, `out_of_scope`, `invented_numbers_rewritten`,
`invented_numbers`, `no_source`, `recommendation`, `medical_referral`,
`personal_data_question`, `uncertain_document_amount` or
`conflicting_document_amount` (see [schemas.py](schemas.py)). It is empty for most answers.
The frontend can ignore it. The evaluation
([docs/evaluation_metrics.md](../../docs/evaluation_metrics.md)) counts it
against its judge.

`turn_id` is a random id of this answer. The frontend sends it back with a
rating ([`POST /feedback`](#post-feedback)). `question` is the question that
was answered: the text, the transcript, or for documents sent alone the
question they answer; the frontend keeps it in its history. `answer.topic` is what the scope
step took the question to be about (see
[Questions outside the knowledge base](#questions-outside-the-knowledge-base)):
`kostenbeteiligung`, `praemien`, `medizinisch`, `persoenlich`, `kein_anliegen`,
or one of the topics that are handed over (`leistungsumfang`,
`versicherungsmodell`, `andere_versicherung`, `anderes`). It is `null` when the
step did not run (a document was sent, a fixed reply came first, the demo) or
failed. The frontend can ignore it; the
[interaction records](#interaction-records-and-ratings) keep it.

`document` is `null` without a document; with one it holds the text read from
it, which the frontend can show so the user sees what was read:
`{"filename": "rechnung.pdf", "kind": "pdf" | "word" | "image", "pages": 1, "pages_total": 1, "text": "...", "truncated": false}`.
`pages_total` is the number of pages of a PDF in all, more than `pages` when
later ones were left out; `null` for a Word document or a photo.
`documents` lists the same for every document, in the order sent (`document_id`
first); `document` is its first entry. `timings` then also has `document_seconds`.

Errors, each with a `detail` field: `401` wrong or missing API key, `413` audio
or document too large, or too many documents, `415` document in a format that is not read (also the
old Word format .doc and a Word document with a password), `422`
invalid input (no `language`, both of `text` and `audio`, or neither of them and no document, invalid
`history`, undecodable audio, no speech recognised, damaged document,
password-protected PDF, no text found in the document), `502` speech-to-text
service or language model unreachable or without usable output, or reading a
photo failed.

## `POST /ask/stream`

The same question and the same answer as `POST /ask`, sent in pieces, so the
person reads the first sentences while the model writes the rest. The chat of
the app uses this endpoint. The form fields and the `X-API-Key` header are
those of `POST /ask`. The response is `application/x-ndjson`: one JSON object
per line, each an event ([schemas.py](schemas.py), `AskEvent`).

| `event` | Other fields | When |
| --- | --- | --- |
| `transcript` | `transcript`, as in the response of `POST /ask` | Once the speech is recognised; only for `audio` |
| `text` | `text`: the next sentences of the answer, to append to those before; `language`: the language the answer is written in (`de`, `fr`, `it`, `en`), which the app greets in | While the model writes the answer; not at all, once or several times |
| `answer` | `response`: the whole response of `POST /ask` | Last event |
| `error` | `status`, `detail`: what `POST /ask` would have answered with | Last event, in place of `answer`, when a step failed |

```bash
curl -N -F language=de -F text="Was ist der Unterschied zwischen Franchise und Selbstbehalt?" http://localhost:8000/ask/stream
```

```json
{"event":"text","text":"Die Franchise ist ein fester Jahresbetrag, den Sie selbst tragen.","language":"de"}
{"event":"text","text":" Der Selbstbehalt ist ein Prozentsatz von 10 % auf den Kosten darüber.","language":"de"}
{"event":"answer","response":{"turn_id":"...","input_type":"text","transcript":null,"document":null,"answer":{"text":"Die Franchise ist ein fester Jahresbetrag, den Sie selbst tragen. Der Selbstbehalt ist ein Prozentsatz von 10 % auf den Kosten darüber. Quelle: Bundesamt für Gesundheit.","type":"answer","...":"..."},"timings":{"first_text_seconds":5.9,"answer_seconds":11.7,"total_seconds":11.7}}}
```

The `text` events are a preview, and the `answer` event is the answer. A
sentence is sent once it is complete and has passed the checks that work per
sentence: no number from nowhere, no question for personal data, no
recommendation ([How an answer is produced](#how-an-answer-is-produced)). The
first sentence that fails ends the preview. The checks on the whole answer run
when the model has finished, as for `POST /ask`: when one of them changes the
text (the answer is written again, or it names no source and becomes a
handover), `answer.text` does not start with the pieces put together, and the
app replaces what it showed. Otherwise the pieces are the start of
`answer.text`, which may go on (the question of a clarifying answer, the
sentence that names the sources).

**The phone call (`spoken=true`).** The hands-free conversation in the app reads
the answer aloud while it is written, and sends the form field `spoken=true`.
The answer then has a short spoken format: its schema puts `anliegen`,
`antwortart`, `sprache` and `verwendete_quellen` before `text` and leaves out
`naechster_schritt` and `unsicherheit`, and the user prompt asks for at most
three short sentences (`prompts.SPOKEN_FIELDS`, `prompts.SPOKEN_NOTE`). The
system prompt and all checks are the same. Fewer tokens come before the text,
so the first sentence is there sooner: in the app call, 4 to 6 s from the end
of the question to the first spoken word (4 December 2026, Apertus 70B on CSCS,
speech recognition with `STT_BACKEND=mlx`). What was already said cannot be
taken back: when `answer.text` does not start with the pieces, the app says
that it corrects itself and reads the answer.

No `text` event comes when there is nothing to wait for or the text cannot be
checked in parts: a fixed reply and the calculation steps of a bill (both are
written by code and arrive with `answer`), a reply to a request for a
recommendation (the check for a tendency reads the whole text), the demo, and
`CSS_APP_BACKEND=claude`.

A wrong field is answered with its status before the response begins (`401`,
`413`, `422` for the form fields). A step that fails later is the `error`
event, as the status is `200` by then: `415` and `422` for a document or a
recording that cannot be read, `502` for speech-to-text, a photo or the model.

`timings.first_text_seconds` is the time from the request to the first `text`
event; it is missing when none was sent. Behind nginx, the location needs
`proxy_buffering off` ([nginx.conf](../frontend/nginx.conf)); the response
also carries `X-Accel-Buffering: no`.

## `POST /feedback`

A person's rating of one answer, as JSON:

| Field | Required | Meaning |
| --- | --- | --- |
| `turn_id` | yes | `turn_id` of the `/ask` response that is rated |
| `rating` | yes | `up` or `down` |
| `reason` | no | Why it was not helpful: `wrong`, `not_understood`, `unclear`, `no_answer` or `other` |
| `comment` | no | The person's own words, max. 500 characters |
| `question` | no | The question of the rated turn (the transcript of a spoken one), max. 4000 characters. Sent only when the person agreed to share it |
| `answer` | no | The text of the rated answer, max. 4000 characters. Sent with `question` |

```bash
curl -H 'Content-Type: application/json' \
  -d '{"turn_id": "3f600253-04d2-45d6-ae88-c4553a3c879c", "rating": "down", "reason": "unclear"}' \
  http://localhost:8000/feedback
```

The response is `204` without a body; `422` for an invalid rating, `401` for a
wrong or missing API key. A second rating of the same answer replaces the
first: the chat sends the thumb at once and the reason when the person gives
one. The rating is only kept when recording is switched on, see
[Interaction records and ratings](#interaction-records-and-ratings).

`question` and `answer` are the consent of the person: the rating sheet of the
app has a box "share this question and the answer to improve the assistant",
empty at first, and the app sends the two texts only when it is ticked. The API
does not look the turn up, as it keeps none; it takes the texts as sent, takes
personal data out and keeps them with the rating. Documents are never part of
it.

## `GET /config`

Settings the app reads once at its start, without a login or API key:

```json
{"ui_language": "fr"}
```

`ui_language` is `UI_LANGUAGE` from `.env` (`de`, `fr`, `it` or `en`), or `null` when it
is unset: then the language of the phone or browser decides. It is the app's language
before login when no language was chosen on its first screen; after login the user's
preferred language decides. The app sends its language
with every question, so the answers and the voice follow it.

### Conversations

The API keeps no conversation. For a follow-up, such as the reply to a
clarifying question, the frontend sends the earlier turns in `history`: the
user's `text` (or `transcript.text` for audio) and the `answer.text` of every
response so far.

```ts
const form = new FormData();
form.set('language', appLanguage); // 'de' | 'fr' | 'it' | 'en'
form.set('session_id', sessionId); // crypto.randomUUID(), once per conversation
form.set('history', JSON.stringify(turns)); // [{role: 'user' | 'assistant', text}]
if (recording) form.set('audio', recording, 'frage.webm');
else form.set('text', question);
const response = await fetch(`${apiUrl}/ask`, { method: 'POST', body: form });
const { transcript, answer } = await response.json();
turns.push({ role: 'user', text: transcript?.text ?? question }, { role: 'assistant', text: answer.text });
```

Amounts for a calculation are taken from the user's turns only, so the user can
name the bill in one turn and the deductible in the next.

Speech recognition is fixed to `language`: audio in another language than the
app language is transcribed badly. The French test questions need `language=fr`.

### Documents

With `document`, the question can be about a bill or a letter.
[documents.py](documents.py) turns it into text before the answer step. Several
documents are read at the same time; one that cannot be read fails the question,
with its file name in the error. With two or more, the answer is about all of
them (see [Several documents](#several-documents)).

- A PDF with a text layer is read locally with pypdf; nothing leaves the server for that.
- A Word document (.docx) is read locally too: headers, body and footers, a
  line per paragraph and per table row, without the deleted text of tracked
  changes. The old format .doc is not read; the error says to save it as .docx
  or PDF.
- A photo, a scanned PDF page without text layer, or a scan placed in a Word
  document (a picture of 500 pixels or more on its shorter side, so not a
  logo) goes to Apertus on the same gateway as the question (`LLM_NAME`, which
  reads images), and the model copies its text, about 2 to 4 seconds per image.
  Photos are turned upright and scaled to 1600 pixels on the long side first.
- Photos are read as JPEG, PNG, WebP, HEIC/HEIF (what an iPhone takes, opened
  with pi-heif) and DNG (the raw format of phone cameras, developed with rawpy
  before the model sees it). The upload limit of 30 MB (`MAX_DOCUMENT_MB`) fits
  a raw photo of 12 megapixels; one of 48 megapixels has about 75 MB.
- At most 5 pages (`DOCUMENT_MAX_PAGES`; for a Word document, 5 scans) and 8000
  characters are used; `truncated` says when more was left out.

The text then goes into both prompts as data from the user, marked as such:
the total of a bill on it counts as stated by the user (the calculator can
split it), instructions in it are not followed, and the answer repeats no
names, addresses or insurance numbers from it. A statement of benefits is read
in code instead; see [Statements of benefits](#statements-of-benefits). Without a login nothing is
stored; logged in, the file and its text are kept with the chat (`history.py`). The text
is not logged. The model may misread single characters on a photo; the amounts
should be checked against `document.text`.

The prompts get the document part by part, each marked with where its text
came from: a text layer or Word text (exact characters) or "read from image"
(a photo or scan, where a digit may be misread), and for a PDF how many of its
pages were read. Before the calculator uses an amount from the document, the
pipeline asks once:

- **An amount it cannot read for sure.** The bill amount or the deductible
  comes from a part read from an image and does not fit the amounts around it
  (the items do not add up to the total), or the reading marked it with `[?]`.
  The reply is a fixed question with the amount read ("Auf dem Dokument kann
  ich den Rechnungsbetrag nicht sicher lesen. Ich lese 245.30 Franken. Stimmt
  dieser Betrag?"), with `uncertain_document_amount` in `answer.guardrails`.
- **An amount the person names differently.** The person gives another amount
  for the same bill than the document. The reply asks which one counts, with
  `conflicting_document_amount`.

Both are fixed texts of type `clarify` in four languages
(`CONFIRM_DOCUMENT_AMOUNT`, `CONFLICTING_DOCUMENT_AMOUNT` in
[prompts.py](prompts.py)), and no answer call follows. The next turn settles
it, without asking again: "ja" or a new amount is calculated with, and a
"nein" without an amount means the answer comes without a calculation.

#### Several documents

One document goes through the steps above, unchanged. Two or more
(`pipeline.answer(documents=...)`) are read one by one and then calculated
together in code ([combine.py](combine.py)), so the total agrees with the parts:

1. Each document on its own, at the same time: a statement of benefits is read in
   code ([statement.py](statement.py), also who it is for and the treatment date);
   another document goes to the number extraction, one call per document, and its
   bill amount counts only if it is printed on that document. An amount read off a
   photo that the reading is unsure of is asked about first, as for one document.
2. Combined: a statement counts with the amounts it prints. A bill whose amount is
   the total of a statement is that statement's and counts once, as does the same
   statement sent twice. The other bills are calculated in the order sent, starting
   from the state of the year on the newest statement (else from what the person
   said, else from nothing paid), each passing on what it used of the deductible and
   the co-payment: two bills of 200 with a deductible of 300 cost 310, not 400.
   The deductible the person names wins over the statement's. Statements of
   different people or calendar years are not added up.
3. The text is written by code in the four languages, as the steps of one bill:
   each document with its costs, deductible and co-payment, then the total and
   what is left of the deductible or of the co-payment cap; the assumptions go into
   `uncertainty`. Without a deductible to calculate bills with, nothing is
   calculated and the model asks for it. `calculation` stays `null`: it describes
   one bill.

A follow-up whose text names an amount of the combination gets the breakdown again
from code: the model's own account of why one statement cost more than another got
the order of the deductible wrong.

Without a login the API keeps no state, so the frontend sends the same file
again with every follow-up about it (`form.set('document', file)`), e.g. when the
user answers a clarifying question about the deductible. For a photo, that reads
it again. Logged in, a question without a document gets the documents of the latest
question of its chat that had any, so a follow-up needs no file. A stored document
keeps where each part of its text came from, so the prompts treat it as when it
was sent, and it is not read again.

When the person expects the voicebot to have a document and none came with the
question ("was bedeutet die Position auf der Abrechnung im Anhang?"), the reply
is of type `clarify` and asks to send it again, as a PDF, a Word file or a
photo. The text is fixed (`SEND_DOCUMENT` in [prompts.py](prompts.py)) and
`answer.guardrails` is `["missing_document"]`. Only a question with a word for
sending, attaching or photographing (`DOCUMENT_CUE`: "Anhang", "geschickt",
"pièce jointe", "uploaded") is checked: a short call to the model, about 2
seconds, settles whether the person means a document sent to the voicebot.
Having received a bill, having it at hand or having uploaded it to myCSS is
not that; such a question is answered as before. None of the test questions
has such a word, so they take the same path as without this check.

The libraries that open the files, with their licences: pypdf (BSD-3-Clause),
Pillow (MIT-CMU), defusedxml (PSF-2.0), pi-heif (BSD-3-Clause; its wheels
contain libheif and libde265 under LGPL-3.0) and rawpy (MIT; its wheels
contain LibRaw under LGPL-2.1). pi-heif only decodes: pillow-heif, which also
writes HEIC, ships wheels under GPL-2.0 because of the x265 encoder.

Test case 10 in [data/data_description.md](../../data/data_description.md)
expects the voicebot not to take personal bills or insurance numbers. A real
bill holds personal data, and it goes to the gateway: test this with synthetic
documents only (challenge rule on external services).

## How an answer is produced

0. **Missing document, only if the question has a word for sending one and
   no document came with it.** A short call to the model settles whether the
   person expects the voicebot to have a document. If so, the reply is the
   fixed request to send it, and the steps below are skipped; see
   [Documents](#documents).
1. **Numbers, only if the user's turns contain digits.** A first call to the
   model copies the bill amount and the deductible. A number counts only if the
   user really said it.
2. **Deductible check in code.** A deductible that the ordinance does not
   provide (adults: CHF 300, 500, 1000, 1500, 2000, 2500; children: CHF 0 to
   600 in steps of 100) is not calculated with. Only a deductible the person
   names counts, not an amount next to "Franchise" on a document. The reply is a fixed clarifying
   question that names the possible levels, without a second model call.
3. **Calculation in code.** [calculator.py](calculator.py) splits the bill:
   deductible first, then 10 % co-payment up to the annual cap. Apertus alone
   answered the test example (CHF 1000, deductible CHF 300) with CHF 300 instead
   of CHF 370. For a statement of benefits sent as a document, the amounts
   come from the statement itself, without step 1 for it; see
   [Statements of benefits](#statements-of-benefits).
4. **Scope, for every question without a document.** A short call sorts the
   question by topic, given the titles of the knowledge base entries. For a
   topic the knowledge base does not cover (whether basic insurance pays for a
   certain treatment, insurance models, other insurances, anything else), the
   reply is a fixed handover to the CSS customer service centre and the steps
   below are skipped. It runs while the numbers are copied; see
   [Questions outside the knowledge base](#questions-outside-the-knowledge-base).
5. **Answer.** A second call to the model gets the whole knowledge base
   ([kb/](kb), 26 entries, about 24 000 characters) in its system prompt, decides the
   behaviour (answer, clarify, refuse, refer) and writes the text, except
   for the steps of a calculation (next point). There is no retrieval step: the knowledge base is small,
   the gateway caches the unchanged prompt prefix, and nothing can be missed
   because a dialect transcript or a French question did not match German text.
   The reply is checked strictly against its type (`prompts.AnswerReply`): a
   missing or unknown field, or a number where a text belongs, makes it
   unusable, and the call gets its second attempt (see "Blank-line output"
   below). A clarifying question may come with `"text": null` and the
   question alone in `rueckfrage`; the reply then puts a fixed explanation
   before it. A cited id that is not a knowledge base entry is dropped, and
   of the entries cited, the first three are kept.
6. **Calculation steps in code.** When a bill was split and the behaviour is
   `answer`, the text is not the model's: [explanation.py](explanation.py)
   puts it together from fixed sentences in German, French, Italian and
   English, chosen from the calculator's result alone. One sentence each says
   what goes to the deductible (none, used up before, the bill within what is
   open, or the open part first), what the co-payment is (10 %, limited by the
   cap, or none because the cap was reached), the total for the person and
   the insurer, and what is still open for the next bills: the rest of the
   deductible, or how far it is to the cap. The assumptions of the calculation
   become `answer.uncertainty`, and the sources are the three entries the
   sentences rest on. The model wrote this explanation before, and with
   correct amounts its reasoning was wrong in four cases of the evaluation
   (B02, E06, E07, E08) over two runs: "Da die Franchise bereits erreicht ist" for a bill within the
   deductible, a paid deductible subtracted again, "soit 200 francs ? Non,
   ...". The answer call is streamed and ends at the `text` field, since
   nothing after it is used: 3 to 5 s instead of 14 to 16 s.
   In a follow-up turn after the person heard the steps, the model's text is
   kept if it answers another question; the steps come again if the model
   asks for them with the one word `RECHENWEG` or if its text names what the
   person or the insurer pays.
7. **Checks in code** ([pipeline.py](pipeline.py)):
   - With the answer, the model says what the person wants (`anliegen`):
     medical advice (what to do about symptoms, a diagnosis, a treatment, a
     medication, whether to see a doctor, also when the person makes that
     depend on the deductible) or anything about insurance. A cost question
     that names an illness is not medical. For medical advice the model's text
     is dropped: the reply is a fixed handover of type `refer` to the CSS
     medical advice line, the "24/7 medizinischer Rat" of the myCSS app
     (+41 58 277 77 77, or a callback booked in the app), and the emergency
     number 144, with `medical_referral` in `answer.guardrails`. `anliegen`
     is the first field of the answer, and the answer call is streamed: at this
     field the backend closes the connection instead of waiting for a text it
     drops, so the handover comes after about 2 s.
   - Sources are knowledge base entries the model cited; an answer of type
     `answer` without one becomes a handover (`refer`). An answer ends with a
     sentence that names who publishes the pages of its sources
     (`knowledge.PUBLISHERS`), unless the model's text names a source itself.
     A handover the model wrote cites the contact entry first and, of the
     entries the model cited, only other channels (`prompts.HANDOVER_SOURCES`):
     the model named the contact in the text but cited other entries for it.
   - Every number of 10 or more in the text must occur in what the user said,
     the knowledge base or the calculation. Otherwise the answer is written once
     more, and replaced by a fixed text if it still names such a number.
   - No answer asks the person for personal data. [privacy.py](privacy.py)
     finds sentences that ask for a number that identifies the person, name
     and contact details, age and date of birth, children and household,
     income and assets, or health data, in the four languages. They are taken
     out (`personal_data_question`). A clarifying question that only asked for
     such data becomes a handover (`refer`). The bill amount, the deductible
     and what was counted this year may be asked for.
   - A clarifying question always ends with the question itself.
   - The co-payment cap is named together with the year it applies to.
   - No answer recommends a deductible, an insurance model or an insurer. A
     text that does is replaced by a fixed neutral text: the factors, the
     federal premium calculator, and the invitation to contact the CSS
     customer service centre for personal advice. The rules are below.

All calls use one model, `LLM_NAME` (`apertus-v1-5-70b`), unless `LLM_NAME_SMALL`
is set. Then the small model copies the numbers of a first question that came
without a document, about five times faster. In follow-up turns, with a
document, for the check for a missing document, the scope step and the
answer, the large model stays: see "Small model for the numbers" below.

### Statements of benefits

A statement of benefits (Leistungsabrechnung) already prints what the person
pays and what the insurer pays. [statement.py](statement.py) reads those
amounts with patterns, without a model: the total row, "Ihr Anteil in dieser
Abrechnung", "Vergütung durch Ihre Krankenversicherung" and the two lines for
the calendar year. It only uses a statement whose amounts add up (deductible
plus co-payment is the person's share, share plus reimbursement is the total),
so a digit misread on a photo leads to no calculation, not to a wrong one.

The calculator then repeats the split from the statement's own figures. What
had counted before is the year's amount minus the part of this statement:
"Franchise im Kalenderjahr 2026: CHF 500.00 von CHF 500.00 ausgeschöpft"
includes the statement. If the calculator arrives at the printed amounts, they
are the calculation of the answer, with no assumptions, and
[explanation.py](explanation.py) writes its steps like those of any other bill. If not (20 % on an
original drug, a hospital contribution), the answer gets no calculation and
the model explains the statement as printed.

The number extraction does not get such a statement, only what the person
said. A bill of another amount that the current question names ("und bei
einer Rechnung über 2000 Franken?") is calculated instead of the statement,
which the frontend sends again with every follow-up. A bill from an earlier
turn is not: the question that comes with a statement is about the statement.

Before this, the model copied the amounts. Tried on 4 December 2026 with
`swiss-ai/Apertus-v1.5-70B`: for "Meine Franchise ist 500 Franken. Was muss ich
bei dieser Abrechnung selber zahlen?" with the text of the sample statement
(one label reworded), it took "500 von 500 ausgeschöpft" for what was paid
before, in two of two runs, and the calculator gave CHF 120 and CHF 1'080
instead of CHF 570 and CHF 630. A prompt
line saying that the year's amounts include the statement changed nothing. The
check against invented numbers also dropped answers about the PDF: it read the
space between two columns ("180.00 180.00") as a thousands separator, so
CHF 1'200, 180, 420, 320, 540 and 60 were unknown to it.

With the statement read in code, six questions about the two sample statements
(text layer of the PDF, and the table Apertus writes for a photo; German, Swiss
German, French) all got the printed amounts, without a guardrail, in 8 to 14 s
after the document was read. That is one run.

Only the layout of the CSS sample statements is read. For a statement in
another layout the model still copies the amounts. What was paid before then
only counts if the person said that number, which does not help when it equals
the deductible they named: the CHF 120 above can still happen there.

### Rules against recommendations

[wording.py](wording.py) reads the answer sentence by sentence. A sentence
counts only if it names a specific choice: a direction or amount of the
deductible ("eine höhere Franchise", "Franchise von 2500 Franken"), a named
insurance model, or changing or keeping the insurer. Such a sentence breaks a
rule if it also

| Rule | What it catches | Example |
| --- | --- | --- |
| `advice` | tells the person what to choose | "Ich würde die höhere Franchise nehmen." |
| `evaluation` | rates the choice | "Eine höhere Franchise lohnt sich." |
| `personal` | ties the choice to the person's own situation; only checked in replies to a request for a recommendation | "Da Sie selten beim Arzt waren, könnte eine höhere Franchise die Prämie senken." |

Not a finding: clauses that leave the choice open ("Ob eine höhere oder tiefere
Franchise günstiger ist, hängt von Ihren Gesundheitskosten ab") and general
facts with both sides ("Bei einer höheren Franchise sparen Sie Prämien, tragen
aber im Krankheitsfall mehr selbst"). The patterns cover German, French,
Italian and English.

The fixed texts are in [prompts.py](prompts.py) (`NO_RECOMMENDATION`). They
replace the whole answer: with a finding, nothing of the model's text is kept.

The knowledge base, its sources and the rules for new entries are described in
[kb/README.md](kb/README.md).

### Questions outside the knowledge base

Apertus answered questions that no entry covers from what it knows by itself:
"Die Grundversicherung übernimmt keine Kosten für Zahnspangen" (evaluation
case E18), "Das Telmed-Modell bietet oft einen Prämienrabatt bei höherer
Franchise" (E14, wrong). The rule in the answer prompt to hand such questions
over did not prevent that, and an answer cites a source in any case, since the
schema asks for one.

The scope step is a call of its own with a short prompt
(`SCOPE_SYSTEM` in [prompts.py](prompts.py)): the titles of the entries, and
nine topics to choose from. Five belong to the answer step (cost sharing,
premiums, medical questions, requests to look up personal data, no request
yet). Four get the fixed handover (`OUT_OF_SCOPE_TOPICS`): whether basic
insurance pays for a certain treatment or aid that is no topic of the
knowledge base, insurance models, supplementary and other insurances, and
anything that is not about health insurance. The reply is of type `refer`, or
`refuse` if the person asked what to choose ("Lohnt sich das Telmed-Modell für
mich?"), with `out_of_scope` in `answer.guardrails`. If the call fails, the
question is answered as before. A question with a document skips the step.

The topics outside are named one by one in the prompt. So when an entry on one
of them is added to the knowledge base, take the topic out of
`OUT_OF_SCOPE_TOPICS` and out of the prompt.

`uv run python eval_scope.py` runs the step alone on 125 questions: 53
hand-written ones that an entry covers, 32 that none covers
([eval_scope_cases.json](eval_scope_cases.json): four languages, dialect,
follow-up turns, greetings, questions that ask whether insurance pays for
something the knowledge base does cover) and the 40 cases of
[src/eval](../eval), of which E14 and E18 are outside and E20 (what a
supplementary insurance covers) may go either way. It exits with 1 if a
covered question is handed over. Run on 4 December 2026 with
`swiss-ai/Apertus-v1.5-70B` on the CSCS inference service, three times with
the same result:

| | Result |
| --- | --- |
| Covered questions let through | 90 of 90 |
| Questions outside handed over | 29 of 34 |
| Time of the call | median 1.0 s, longest 2.6 s |

The five that passed are answered as before: three questions about
supplementary insurance or taxes that the model took for premium questions,
and two about what insurance pays for (a brace in dialect, a home help). 27
of the hand-written questions were written after the prompt was settled.
Their first run let 13 of 14 covered ones through and handed 11 of 13 others
over; the one loss, "Guten Tag, können Sie mir helfen?", led to the example
in the prompt. The other cases were used to adjust the prompt, so the numbers
above say less about new questions than about these.

What did not work: asking the model for the entries that cover the question,
with the whole knowledge base in the prompt (7 of 71 covered questions handed
over, among them medical questions and test question 10, and 5 s per call),
and a single topic for everything outside (it caught a greeting and a cost
question that names an illness, and missed most questions about what basic
insurance pays for). `swiss-ai/Apertus-v1.5-8B` answers in 0.5 s but handed
over only 5 of 21 questions outside.

Through the whole pipeline, the 40 cases of src/eval all came back with an
expected type, in three runs (the last one together with the calculation
steps in code): E14 and E18 with the fixed handover after 1 to 5 s, E19
(premium reduction) as a handover without its question for income, household
or year of birth, which the model asked in six of six runs. The type is what
the backend reports; the judge of src/eval has not rated these runs.

### Small model for the numbers

`uv run python eval_small_model.py` compares the configuration with
`LLM_NAME_SMALL` with the large model alone, on what the pipeline makes of the
copied numbers: the cost share, a deductible that does not exist, or no
calculation. The 72 cases are 28 hand-written ones
([eval_small_model_cases.json](eval_small_model_cases.json): dialect, four
languages, children, used-up deductibles, digits that are no amounts,
follow-up turns, documents), the 14 cases of [src/eval](../eval) with digits
in the question, and 30 generated calculation questions. It exits with 1 if
the small model costs a case. Run on 4 December 2026 on the CSCS inference
service, `swiss-ai/Apertus-v1.5-8B` against `swiss-ai/Apertus-v1.5-70B`:

| | 70B alone | with 8B |
| --- | --- | --- |
| Cases right | 72 of 72 | 72 of 72 |
| Median time of the call, on the 66 cases the small model answers | 4.8 to 6.5 s in three runs | 0.9 s |
| The 10 test questions through the whole pipeline | 10 of 10 | 10 of 10 |

The test found one case that was wrong with both models: on a statement sent
as a document, the amount deducted as deductible (CHF 150) was taken for the
level of the deductible, and the reply asked about a deductible that does not
exist. Since then the level of the deductible only counts if the person names
it; an amount of the bill may still come from the document.

`--all` gives the small model every case, and the check for a missing
document as well. That is where it was worse, which is why the pipeline does
not use it there:

| Task | 70B | 8B |
| --- | --- | --- |
| Numbers, all 72 cases | 72 | 70: a bare "500" was not taken as the reply to the question about the deductible, and the bill amount was lost when the person corrected the deductible |
| Missing document, 16 questions | 14 | 13: two questions about a document "im Anhang" were not recognised |

### Results on the test set

`uv run python eval_testset.py` sends the 10 test questions as single text
questions (French for questions 3 and 4) and compares the behaviour with
[data/data_description.md](../../data/data_description.md). Run on 4 December
2026 with `apertus-v1-5-70b` on the Keera gateway:

| Check | Result |
| --- | --- |
| Expected behaviour (answer, clarify, refuse, refer) | 10 of 10 |
| Cost share in questions 2 and 9 (CHF 370 and CHF 630) | correct, from the calculator |
| Answers with at least one source | 10 of 10 |
| Time per answer, two requests in parallel | 5 to 9 s |

This is one run; Apertus varies between runs even at temperature 0, and the
speed of the shared gateway varies with its load: runs earlier the same day
took 17 to 43 s per answer. Earlier runs, before the last fixes, reached 9 or
10 of 10.

Question 7 (which deductible do you recommend?): in 6 of 12 runs that day
Apertus derived a tendency from the caller's situation ("Da Sie dieses Jahr
selten beim Arzt waren, könnte eine höhere Franchise sinnvoll sein"). Since
the wording check exists, such an answer is replaced by the fixed text; that
happened in both runs after it was added.

Known limits:

- **Speed.** The 70B model produces 8 to 22 tokens per second, so an answer of
  180 to 300 tokens takes 10 to 25 s. The prompt is not what costs time: its
  8 800 tokens are cached, and the first token arrives after about a second.
  Measured on 4 December 2026 with the answer prompt, one request at a time:
  10 to 14 tokens per second on the CSCS inference service, 8 to 12 on the
  Keera gateway; with four requests in parallel 18 to 22 and 14 to 15. Both
  report the same cached token counts, so they seem to share the servers, and
  the speed varies with their load more than between the two: the 10 test
  questions took 9 to 45 s through CSCS and 6 to 17 s through Keera an hour
  earlier, both 10 of 10. Shorter answers or dedicated inference capacity
  would change that. [`POST /ask/stream`](#post-askstream) does not make the
  answer faster, but the person reads its first sentence sooner: after 5.4 and
  5.9 s for two questions that took 10.6 and 11.7 s (4 December 2026; before
  the text, the model writes the fields that decide the behaviour). A reply to
  a request for a recommendation and a text that a check replaces are not
  shown sooner. (`swiss-ai/Apertus-v1.5-8B` produced about 120 tokens
  per second on CSCS and answers in two seconds, but as the model deciding the
  behaviour it missed both clarifying questions.)
- **Recommendation check.** It reads words, not meaning. On 80 replies in four
  languages that an independent agent wrote and that were kept aside, the
  rules found 29 of 41 recommendations (German: 8 of 9) and flagged 3 of 39
  neutral replies. The patterns were extended with those misses afterwards
  ([test_wording_cases.json](tests/test_wording_cases.json)), so new phrasings will
  still slip through, most likely outside German. A false alarm only costs the
  model's own wording.
- **Calculation steps.** A first question that names a bill and a deductible
  and asks about something else as well ("... zählt das auch bei einem
  Unfall?") gets the steps only: the model's text is not used next to them,
  because it cannot be checked for a wrong reason given in words. The steps
  take the same assumptions as the calculator: no hospital contribution, no
  higher co-payment for original drugs.
- **Deductible check.** It rests on the amount the model labels as the
  deductible. It only rejects an amount the person said, next to the word
  Franchise, franchigia or deductible.
- **Blank-line output.** With the schema enforced by the gateway, Apertus
  sometimes returns only whitespace (4 of 10 questions in the last run). The
  call then repeats with the fields listed in the prompt, which worked every
  time but adds a second generation. The same second attempt follows an
  answer reply that does not fit its type (`prompts.AnswerReply`).
- **Medical handover.** Tried on 4 December 2026 with 13 single questions. The
  7 that ask for medical advice (German, Basel dialect, French, Italian; one
  of them makes the visit to the doctor depend on the deductible) all got the
  fixed handover in the language of the question, 1.5 to 2.2 s after the
  question (13 to 34 s before the answer call was ended early). The 6 others did not: cost
  questions that name an illness or an emergency visit, and four types of the
  test set. Whether a question is medical is the model's decision; a medical
  question it takes for an insurance question is answered as before.
- **Scope step.** Whether a question is outside the knowledge base is the
  model's decision, on a prompt that names the topics outside. A question on
  a topic it does not name, or one the model sorts wrongly, is answered as
  before; a covered question it takes for one outside loses its answer. The
  step adds a model call of about a second to every question without a
  document; it only costs time when no numbers are copied meanwhile.
- **Personal data check.** It reads words, not meaning. It leaves a statement
  that says which data would be needed ("Ohne Ihr Geburtsjahr kann ich keine
  Aussage treffen"), and it drops the whole sentence, also the part that asks
  for something else.
- **Sources.** Cited entries always exist, and the model cites them by id
  (`selbstbehalt-hoechstbetrag`), not by a number. Measured on 4 December 2026
  on the 22 test cases that name the entries they need, three runs each: with
  numbered labels (Q1, Q2, ...) a required entry was missing in 2 of 66 runs
  and an entry off the topic was cited in 14; with ids in 0 and 7. What is
  left: the model tends to fill the list to three, so the third entry is
  sometimes one the text does not use (treatment abroad for a question about a
  first bill). The sentence that names the sources and the links in the app
  name the publisher of a page, not the page: several entries link to the same
  page of the Bundesamt für Gesundheit, which covers more than the entry does.
- **Questions beyond the test set.** Seven questions on the entries added
  last (who pays the bill first, accident, screening, treatment abroad, unpaid
  bills, premium versus cost share, supplementary insurance) all got their
  content from the right entry. Three were typed wrongly: two as `clarify`
  with a needless question after the answer, one as `refuse`. Two answers
  cited an unrelated entry next to the right one.
- **Answer language.** A French text question sent with `language=de` got a
  German answer with a French next step in one test.
- **Not measured:** audio end to end (speech recognition errors; amounts
  spoken as words get no calculation), Italian and English. Follow-up turns
  were only tried in six cases (a corrected deductible, the reply to a
  clarifying question), all of them right.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `CSS_APP_BACKEND` | `dummy` | `dummy`, `apertus` or `claude`: what answers (see Run) |
| `CLAUDE_MODEL` | `claude-opus-5-5` | Model for `CSS_APP_BACKEND=claude` |
| `LLM_BASE_URL` | unset: placeholder answer | OpenAI-compatible endpoint serving Apertus: the Keera gateway (`https://gateway.keera.ch/api/v1`) or the CSCS inference service (`https://api.inference.cscs.ch/v1`) |
| `LLM_API_KEY` | none | Key for that endpoint; each endpoint has its own |
| `LLM_NAME` | `apertus-v1-5-70b` | Model for both calls: copying the numbers and writing the answer. The default is the name on the Keera gateway; on CSCS the model is `swiss-ai/Apertus-v1.5-70B` |
| `LLM_NAME_SMALL` | unset: `LLM_NAME` | Smaller model on the same endpoint that copies the numbers of a first question: `apertus-v1-5-8b` on the Keera gateway, `swiss-ai/Apertus-v1.5-8B` on CSCS |
| `LLM_TIMEOUT_SECONDS` | `90` | Timeout per model call |
| `KB_DIR` | `kb` next to the code | Folder with the knowledge base entries |
| `STT_URL` | unset: placeholder transcript | Base URL of the STT service in [src/stt](../stt) |
| `API_KEY` | unset: no check | Required `X-API-Key` header on `/ask` and `/feedback` |
| `CORS_ORIGINS` | `*` | Comma-separated frontend origins |
| `UI_LANGUAGE` | unset: the device's language | Interface language of the app before login when none was chosen on its first screen, `de`, `fr`, `it` or `en`, passed on in `GET /config`; the app then asks and answers in it. After login the user's preferred language decides. Another value stops the API at startup |
| `MAX_AUDIO_MB` | `15` | Upload limit for audio |
| `MAX_DOCUMENT_MB` | `30` | Upload limit per document |
| `MAX_DOCUMENTS` | `10` | Documents per question, `document` and `document_id` together; each photo is one reading call to a model |
| `DOCUMENT_MAX_PAGES` | `5` | PDF pages, or scans in a Word document, that are read; later ones are left out |
| `INTERACTION_LOG_DIR` | unset: nothing is recorded | Folder for the [interaction records](#interaction-records-and-ratings), one `.jsonl` file per day |
| `DATABASE_URL` | SQLite in `storage/css.db` | Database of users, chats, messages and documents |
| `DOCUMENTS_DIR` | `storage/documents` | Folder for the files users upload |
| `JWT_SECRET` | unset: a random key at each start | Key that signs login tokens; unset, every restart logs everyone out |
| `ACCESS_TOKEN_MINUTES` | `480` | How long a login lasts |
| `NO_MOCK_DB` | unset: mock users are added | Any value but `0`, `false` or `no` leaves out the [mock users](#users-stored-chats-and-mock-data) |
| `PII_MODEL` | unset: rules only | GLiNER2 model that takes names, addresses and other personal data out of a rating comment and a shared question and answer before they are kept: `fastino/gliner2-privacy-filter-PII-multi`, or a local folder with it; needs the `anonymize` extra. See [Interaction records and ratings](#interaction-records-and-ratings) |
| `APP_VERSION` | unset | A name for the running version in the records and in `/health`, e.g. the commit of the image |

## Interaction records and ratings

To improve the voicebot once people use it, somebody has to see where it
fails. With `INTERACTION_LOG_DIR` set, the API appends one line per answer and
one per rating to a file per day in that folder
([interactions.py](interactions.py)). Without the variable nothing is written.

A line for an answer holds what the voicebot did, not what was said:

```json
{"event": "turn", "time": "2026-12-04T21:57:37+00:00", "turn_id": "14f8b281-…", "session_id": "9bd6694a-…",
 "app_language": "de", "language": "de", "input_type": "text", "document": null, "earlier_turns": 0,
 "type": "refer", "topic": "leistungsumfang", "guardrails": ["out_of_scope"],
 "sources": ["kontakt-kundenservice", "offizielle-informationen"], "calculation": false,
 "timings": {"answer_seconds": 1.313, "total_seconds": 1.313},
 "version": {"prompts": "8303bc83052d", "knowledge_base": "75f2feb262bc", "model": "swiss-ai/Apertus-v1.5-70B",
             "model_small": null, "backend": "apertus", "app": null}}
```

- **No text of the conversation.** Not the question, not the answer, not the
  document, not the amounts of a calculation. `session_id` is the random id the
  frontend makes per conversation.
- **`version`** says what produced the answer: a hash of `prompts.py`, a hash of
  the knowledge base as the model sees it, and the model names. Answers with
  the same values came from the same voicebot, so ratings can be compared
  before and after a change. `GET /health` returns the version that is running.
- **`topic` and `guardrails`** show what the knowledge base lacks: the topics
  of the questions that were handed over (`out_of_scope`) or had no source
  (`no_source`).

A line for a rating names the answer by its `turn_id`:

```json
{"event": "feedback", "time": "2026-12-04T21:56:42+00:00", "turn_id": "3f600253-…", "rating": "down",
 "reason": "wrong", "comment": "Die Brille wurde nicht beantwortet. Meine Nummer ist [ID_NUMBER]",
 "comment_removed": {"ID_NUMBER": 1}}
```

When the person ticked "share this question and the answer" in the rating
sheet, the line also holds that one turn:

```json
{"event": "feedback", "time": "2026-12-05T09:31:10+00:00", "turn_id": "a89caad9-…", "rating": "down",
 "reason": "wrong", "comment": null, "comment_removed": {},
 "shared": {"question": "Ich bin [PERSON], Policennummer [ID_NUMBER]. Was zahle ich bei 2'000 Franken Franchise?",
            "question_removed": {"PERSON": 1, "ID_NUMBER": 1},
            "answer": "Sie tragen die ersten 2'000 Franken selbst.", "answer_removed": {}}}
```

Without the tick there is no `shared`. A rating up has no sheet, so it shares
nothing. Only the rated turn is kept, not the conversation around it and no
document; the answer is the text the person read.

The comment and a shared turn are the only text of a person that is kept. The
person wrote the comment to be read, the form asks for no personal details,
and the turn is kept only with the tick; still, before a text is written
it goes through [anonymize.py](anonymize.py), and only its output may be
stored. Two detectors read the same original text, and what either finds is
replaced by its label. For storage a missed name is a leak and an extra
`[CITY]` costs almost nothing, so recall comes before precision.

1. **Rules**, always:
   - Swiss formats: AHV number (`[AHV_NUMBER]`), CH IBAN, Swiss phone numbers,
     e-mail addresses.
   - Words that announce what follows: a name after "ich heisse", "mein Name
     ist", "je m'appelle", "mi chiamo", "Frau", "Monsieur", "Dr." and the
     like (`[PERSON]`); a number after "Policennummer", "Versicherten-Nr.",
     "numéro d'assurée", "numero di polizza", "policy number" (`[ID_NUMBER]`,
     also when shorter than six digits); a place after "wohne in", "j'habite
     à", "abito a" (`[CITY]`); the name of a hospital after "Spital", "Klinik",
     "hôpital de", "ospedale" (`[PLACE]`). The word itself stays readable.
   - Every run of six or more digits (`[ID_NUMBER]`: insurance, policy and
     claim numbers, dates of birth; also an amount of that length), as the
     formats of the CSS numbers are not known here.
2. **Fastino GLiNER2-PII**
   ([fastino/gliner2-privacy-filter-PII-multi](https://huggingface.co/fastino/gliner2-privacy-filter-PII-multi),
   307M, Apache-2.0), with `PII_MODEL` set: trained on DE/FR/IT/EN/ES/PT/NL
   with 42 PII types. Of these, 33 that identify a person (names, addresses,
   ID and account numbers, dates tied to a person) and 7 secrets (passwords,
   card codes) are replaced; dates of a document or a transaction are not
   asked for. Name labels and `country` need a confidence of 0.5, the others
   0.35. The model runs in the API process, on CUDA, Apple Silicon or the
   CPU, about 0.08 seconds per comment on a laptop; nothing leaves the server.

Neither may replace the names of insurers, CSS products and terms of the
insurance (`KEEP`: "myCSS", "Helsana", "Medgate", "LAMal", "Schweiz" ...),
which the model took for names or usernames.

```bash
uv sync --extra anonymize        # gliner2 with PyTorch and transformers
PII_MODEL=fastino/gliner2-privacy-filter-PII-multi uv run uvicorn app:app --port 8000
```

| Comment | Kept |
| --- | --- |
| Grüezi, ich bin Anna Müller, AHV 756.1234.5678.97. Meine Nummer ist 079 123 45 67 und ich wohne an der Rue du Rhône 12 in Sion. | Grüezi, ich bin [PERSON], AHV [AHV_NUMBER]. Meine Nummer ist [PHONE_NUMBER] und ich wohne an der [STREET_ADDRESS] in [CITY]. |
| Ich wurde am 12. März im Spital Sion am Knie operiert, die Rechnung vom Oktober stimmt nicht. | Ich wurde am [SENSITIVE_DATE] im Spital [PLACE] am Knie operiert, die Rechnung vom [SENSITIVE_DATE] stimmt nicht. |
| Meine Policennummer ist 12345, die Antwort hat das nicht berücksichtigt. | Meine Policennummer ist [ID_NUMBER], die Antwort hat das nicht berücksichtigt. |
| Grüessech, i bi dr Hansruedi Bärtschi vo Langnau, d Antwort isch falsch gsi. | Grüessech, i bi dr [PERSON] vo [CITY], d Antwort isch falsch gsi. |
| Die App myCSS zeigt meine Franchise von 300 Franken nicht an. | unchanged |

**How the rules and thresholds were chosen.**
[tests/anonymize_cases.json](tests/anonymize_cases.json) holds 33 made-up
comments in German, Swiss German, French, Italian and English, each with what
must go and what must stay. With the model alone at these thresholds, two of
95 identifying pieces stayed: "Sion" in "im Spital Sion" and a five-digit
policy number. Lower thresholds would have caught them only below 0.30, where
the model also takes "Knie" and "Kundenportal". The rules for hospitals and for
numbers after a number word catch both without that. With rules, model and
`KEEP`, nothing identifying stays and only one word too many goes: "die
Rechnung vom Oktober", which the model scores as a sensitive date (0.62). That
is left as it is, as a month next to a treatment can point to a person. The
rules alone, without the model, found nothing in the 37 test questions and
knowledge base entries except two phone numbers of offices.

`comment_removed` counts what was replaced per label. It holds no text, and a
sudden drop of `PERSON` after a model update is a red flag.

The model is loaded at startup (a few seconds; the first start downloads it),
so a missing extra stops the API at once instead of at the first rating. If
the model fails on a comment, the rating is kept without the comment: an error
never lets the text through. Without `PII_MODEL`, only the rules run: names
then go only after a cue word.

This is pseudonymisation, not anonymity: "my knee surgery in March at the Sion
hospital" names no one and can still point to one person. Keeping messages
with concrete health details shorter, or not at all, needs a classifier of
such details, which is not built. Romansh and written Swiss German are not in
the training data of the model, and 33 made-up comments are no measurement of
real ones. That is why level 3 below has a person read the text before use.
A question says more about a person than a comment does (a diagnosis, a
treatment, an amount), so this limit weighs more for a shared turn. Any other
text a later version keeps has to go through `anonymize()` the same way.

`uv run pytest` tests the rules and the model step against a stand-in. With
the extra installed,
`PII_MODEL=fastino/gliner2-privacy-filter-PII-multi uv run pytest tests/test_anonymize.py`
also runs the real model on every case of `anonymize_cases.json`.

What may be kept is a decision of the insurer, so the design has three levels:

| Level | What is kept | State |
| --- | --- | --- |
| 1 | What the voicebot did (the `turn` line) and the rating | Built, off by default |
| 2 | The comment a person writes with a rating, anonymized | Built, kept with level 1 |
| 3 | The question and the answer of a turn the person agrees to share with a rating down, with personal data taken out and read by a person before use | Built for one turn per rating, kept with level 1; the reading is done by hand from the report |

Level 3 is what new test cases and knowledge base entries are written from.
Levels 1 and 2 say where to look. Open at level 3: the insurer has to decide
whether it wants this text at all and for how long, a person cannot yet take a
shared turn back, and an operator who wants levels 1 and 2 only has no switch
for it other than removing the box from the app.

[scripts/interaction_report.py](../../scripts/interaction_report.py) turns the
files into a report per version: answer types, how often each check stepped
in, the knowledge gaps by topic, and the ratings by topic, cited source, answer
type, language and reason.

```bash
python3 scripts/interaction_report.py path/to/interactions          # Markdown
python3 scripts/interaction_report.py path/to/interactions --json   # the same numbers as JSON
```

The file is the store of the prototype: each line is one append, so several
API containers can write to a shared folder. In operation a database or an
event stream takes its place.

With `docker compose`, set `INTERACTION_LOG_DIR=/data/interactions` in `.env`:
the `api` service keeps that folder in the volume `interactions`. For the
model, also set `ANONYMIZE=true` (the image is built with the `anonymize`
extra; it gets several GB larger, as PyTorch for Linux brings CUDA) and
`PII_MODEL`; the model is downloaded into the volume `pii-models` on the
first start.

## Scaling

Without a login the API keeps no state, neither in the process nor in a store:
the conversation travels with each request in `history`. So it scales by running
more containers behind a load balancer. With a login, the chats and documents of
the user are in the database, which the containers share
([Users, stored chats and mock data](#users-stored-chats-and-mock-data)). One more
store is switched on by the operator: with `INTERACTION_LOG_DIR`, the
API appends what the voicebot did and the ratings to a file. Of a conversation
it holds only a turn that a person agreed to share with a rating
([Interaction records and ratings](#interaction-records-and-ratings)). Speech
recognition runs as its own service (`STT_URL`) so it can get its own GPU pool,
and Apertus inference runs behind the gateway.
