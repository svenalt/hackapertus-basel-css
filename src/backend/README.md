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

As a container, the same image for laptop, Swiss cloud VM, Kubernetes or on-premises:

```bash
cd src/backend
docker build -t voicebot-api .
docker run --rm -p 8000:8000 --env-file ../../.env voicebot-api
```

In a container, `localhost` is the container itself. To reach the STT service on
the host, set `STT_URL=http://host.docker.internal:8001`.

## `POST /ask`

Form fields (`multipart/form-data`; send exactly one of `text` or `audio`):

| Field | Required | Meaning |
| --- | --- | --- |
| `text` | one of the two | The question as text, max. 2000 characters |
| `audio` | one of the two | Audio file in any format PyAV can decode (wav, mp3, webm/opus, mp4), max. 15 MB |
| `language` | yes | `de`, `fr`, `it` or `en`: the user's app language. Speech recognition expects this language and gets its vocabulary prompt. The answer comes in the language of the question; the app language decides when the question does not show it ("300") |
| `session_id` | no | Random id per conversation, e.g. `crypto.randomUUID()`, max. 100 characters. Only ties the log lines of a conversation together; it identifies no person and nothing is stored under it |
| `history` | no | The earlier turns of the conversation as a JSON array, oldest first: `[{"role": "user", "text": "..."}, {"role": "assistant", "text": "..."}]`. Each text max. 2000 characters; the latest 10 turns are used |
| `document` | no | A PDF or photo (JPEG, PNG, WebP) the question is about, such as a bill, max. 10 MB. Only together with `text` or `audio`; see [Documents](#documents) |

Header `X-API-Key` is required when `API_KEY` is set.

```bash
curl -F language=de -F text="Was ist der Unterschied zwischen Franchise und Selbstbehalt?" http://localhost:8000/ask
curl -F language=de -F audio=@../../data/01_basel_frage01.wav http://localhost:8000/ask
curl -F language=de -F text="Was muss ich davon selber zahlen?" -F document=@rechnung.pdf http://localhost:8000/ask
```

```json
{
  "input_type": "audio",
  "transcript": {"text": "Guten Tag, ich rufe an, weil ...", "language": "de"},
  "answer": {
    "text": "...",
    "type": "answer",
    "language": "de",
    "sources": [{"title": "...", "url": "https://...", "excerpt": "..."}],
    "uncertainty": "...",
    "next_step": null,
    "calculation": null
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
[calculator.py](calculator.py), not from the language model.

`document` is `null` without a document; with one it holds the text read from
it, which the frontend can show so the user sees what was read:
`{"filename": "rechnung.pdf", "kind": "pdf" | "image", "pages": 1, "text": "...", "truncated": false}`.
`timings` then also has `document_seconds`.

Errors, each with a `detail` field: `401` wrong or missing API key, `413` audio
or document too large, `415` document neither PDF nor JPEG, PNG or WebP, `422`
invalid input (no `language`, both or neither of `text` and `audio`, invalid
`history`, undecodable audio, no speech recognised, damaged or
password-protected PDF, no text found in the document), `502` speech-to-text
service or language model unreachable or without usable output, or reading a
photo failed.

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
[documents.py](documents.py) turns it into text before the answer step:

- A PDF with a text layer is read locally with pypdf; nothing leaves the server for that.
- A photo, or a scanned PDF page without text layer, goes to Apertus on the same
  gateway as the question (`LLM_NAME`, which reads images), and the model copies
  its text, about 2 to 4 seconds per image. Photos are turned upright and scaled
  to 1600 pixels on the long side first.
- At most 5 pages (`DOCUMENT_MAX_PAGES`) and 8000 characters are used; `truncated`
  says when more was left out.

The text then goes into both prompts as data from the user, marked as such:
amounts on it count as stated by the user (the total of a bill can be split by
the calculator), instructions in it are not followed, and the answer repeats no
names, addresses or insurance numbers from it. Nothing is stored and the text
is not logged. The model may misread single characters on a photo; the amounts
should be checked against `document.text`.

The API keeps no state, so the frontend sends the same file again with every
follow-up about it (`form.set('document', file)`), e.g. when the user answers
a clarifying question about the deductible. For a photo, that reads it again.

Test case 10 in [data/data_description.md](../../data/data_description.md)
expects the voicebot not to take personal bills or insurance numbers. A real
bill holds personal data, and it goes to the gateway: test this with synthetic
documents only (challenge rule on external services).

## How an answer is produced

1. **Numbers, only if the user's turns contain digits.** The small model
   (`LLM_FAST_NAME`) copies the bill amount and the deductible. A number counts
   only if the user really said it.
2. **Calculation in code.** [calculator.py](calculator.py) splits the bill:
   deductible first, then 10 % co-payment up to the annual cap. Apertus alone
   answered the test example (CHF 1000, deductible CHF 300) with CHF 300 instead
   of CHF 370.
3. **Answer.** The large model (`LLM_NAME`) gets the whole knowledge base
   ([kb/](kb), 18 entries, about 15 000 characters) in its system prompt, decides the
   behaviour (answer, clarify, refuse, refer) and writes the text with the
   computed amounts. There is no retrieval step: the knowledge base is small,
   the gateway caches the unchanged prompt prefix, and nothing can be missed
   because a dialect transcript or a French question did not match German text.
4. **Checks in code** ([pipeline.py](pipeline.py)):
   - Sources are knowledge base entries the model cited; an answer of type
     `answer` without one becomes a handover (`refer`).
   - Every number of 10 or more in the text must occur in what the user said,
     the knowledge base or the calculation. Otherwise the answer is written once
     more, and replaced by a fixed text if it still names such a number.
   - A clarifying question always ends with the question itself.
   - The co-payment cap is named together with the year it applies to.

The knowledge base, its sources and the rules for new entries are described in
[kb/README.md](kb/README.md).

### Results on the test set

`uv run python eval_testset.py` sends the 10 test questions as single text
questions (French for questions 3 and 4) and compares the behaviour with
[data/data_description.md](../../data/data_description.md). Run on 4 December
2026 with `apertus-v1-5-70b` and `apertus-v1-5-8b` on the Keera gateway:

| Check | Result |
| --- | --- |
| Expected behaviour (answer, clarify, refuse, refer) | 10 of 10 |
| Cost share in questions 2 and 9 (CHF 370 and CHF 630) | correct, from the calculator |
| Answers with at least one source | 10 of 10 |
| Time per answer, two requests in parallel | 17 to 43 s |

This is one run; Apertus varies between runs even at temperature 0. Earlier runs
of the same day, before the last fixes, reached 9 or 10 of 10.

Known limits:

- **Speed.** The 70B model produced 5 to 20 tokens per second on the shared
  gateway, so an answer of 80 words takes 10 to 40 s. Shorter answers, the 8B
  model for answers (not tested for answer quality; as the model deciding the
  behaviour it missed both clarifying questions) or dedicated inference
  capacity would change that.
- **Recommendation requests.** In the last run the answer to question 7 was
  typed `refuse` but leaned ("könnte eine höhere Franchise sinnvoll sein").
  Nothing in code checks the wording yet.
- **Blank-line output.** With the schema enforced by the gateway, Apertus
  sometimes returns only whitespace (3 of 10 questions in the last run). The
  call then repeats with the fields listed in the prompt, which worked every
  time but adds a second generation.
- **Sources.** Cited entries always exist, but some answers list one that the
  text barely uses.
- **Not measured:** audio end to end (speech recognition errors; amounts
  spoken as words get no calculation), Italian and English, and conversations
  with follow-up turns.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `LLM_BASE_URL` | unset: placeholder answer | OpenAI-compatible endpoint serving Apertus |
| `LLM_API_KEY` | none | Key for that endpoint |
| `LLM_NAME` | `apertus-v1-5-70b` | Model that writes the answer |
| `LLM_FAST_NAME` | `apertus-v1-5-8b` | Model that copies the numbers from the question |
| `LLM_TIMEOUT_SECONDS` | `90` | Timeout per model call |
| `KB_DIR` | `kb` next to the code | Folder with the knowledge base entries |
| `STT_URL` | unset: placeholder transcript | Base URL of the STT service in [src/stt](../stt) |
| `API_KEY` | unset: no check | Required `X-API-Key` header on `/ask` |
| `CORS_ORIGINS` | `*` | Comma-separated frontend origins |
| `MAX_AUDIO_MB` | `15` | Upload limit for audio |
| `MAX_DOCUMENT_MB` | `10` | Upload limit for documents |
| `DOCUMENT_MAX_PAGES` | `5` | PDF pages read; later pages are left out |

## Scaling

The API keeps no state, neither in the process nor in a store: the conversation
travels with each request in `history`. So it scales by running more containers
behind a load balancer, and no user statements are stored on the server. Speech
recognition runs as its own service (`STT_URL`) so it can get its own GPU pool,
and Apertus inference runs behind the gateway.
