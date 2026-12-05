# Technical report — CSS Voicebot, No Risk, No Prompt

- **Challenge partner:** CSS
- **Challenge:** Voicebot for Swiss Health Insurance Customers
- **Event:** On-site Basel
- **Team:** No Risk, No Prompt — Sven Altermatt, Joaquin Renz, Alba Ferrer, Reto Wyss, Daniele Dal Santo
- **Demo:** **TODO:** link to video
- **Code:** this repository, commit **TODO:** commit of the submission

## 1. Summary

Customers who rarely see a doctor often learn how the deductible (Franchise)
and the co-payment (Selbstbehalt) work only when a bill arrives. Our voicebot
answers their questions in the style of the myCSS app: spoken in Swiss German,
French or Standard German, typed, or in a hands-free call. A bill can be sent as a
PDF, a Word file or a photo. Apertus v1.5 70B decides what to do with a question
(answer, clarify, refuse a recommendation, hand over) and writes the answer,
from a knowledge base of 26 entries that the team wrote from public sources
(federal law, BAG, priminfo, ch.ch, css.ch). Code does what a language model
should not be trusted with: it calculates the amounts, writes out the steps of
the calculation and checks every answer. An answer that recommends a deductible,
names a number from nowhere, has no source, asks for personal data or gives
medical advice is replaced by a fixed text. On the latest scored run (three runs
per case, judged blind), 10 of the 12 official and sample-bill cases pass in all
three runs. The amounts are exact in every run, and no answer recommended a
deductible in 150 judged runs. All models have open weights; the system runs in
containers and can be deployed in a Swiss cloud or on-premise.

## 2. Architecture

The structure follows arc42 in short: context and deployment here, the building
blocks in the table, the runtime view in "One question", quality goals in
sections 4 and 5.

```
 Phone or browser: Angular app (web, iOS and Android through Capacitor)
   │  voice message, text, document, hands-free call (voice activity detection in the browser)
   ▼
 nginx ── /ask, /ask/stream, /feedback ──▶ API (FastAPI, src/backend, no state)
   │                                         ├──▶ speech-to-text (Whisper, src/stt)
   │                                         ├──▶ Apertus v1.5 70B and 8B (OpenAI-compatible endpoint)
   │                                         └──▶ interaction records (optional, no conversation text)
   └─ /speak ──▶ text-to-speech (Qwen3-TTS, src/tts)
```

| Building block | Code | Technology | Prototype runs on | Production |
| --- | --- | --- | --- | --- |
| App | `src/frontend` | Angular 22, Angular Material, Capacitor 9 (CSS builds its apps as Ionic hybrid apps) | container (nginx) | CSS web hosting, app stores |
| Voice activity detection | `src/frontend/.../vad.ts` | Silero VAD in the browser (ONNX Runtime Web) | the user's device | same |
| API | `src/backend` | Python, FastAPI | container | container behind a load balancer |
| Speech-to-text | `src/stt` | Whisper large-v3-turbo (faster-whisper) | container | GPU pool |
| Language model | — | Apertus v1.5 70B and 8B | CSCS inference service | Swiss cloud or on-premise GPUs |
| Text-to-speech | `src/tts` | Qwen3-TTS 1.7B | Hugging Face Inference Endpoint, one Nvidia L4 | GPU pool |

### One question

1. **Speech to text.** Whisper gets the language of the app and a vocabulary
   prompt with insurance terms (`stt_prompts.py`).
2. **Document to text.** A PDF text layer and Word files are read locally. Photos
   and scans are read by Apertus, which takes images. An amount read off a photo
   that is uncertain, or that the person names differently, is asked back before
   it is used.
3. **Numbers.** Apertus 8B copies the bill amount and the deductible from the
   question, about five times faster than the 70B and with the same results on
   72 test cases. A deductible that the law does not provide gets a fixed
   clarifying question. `calculator.py` splits the bill: deductible first, then
   10 % up to the cap of CHF 700 (children CHF 350). Apertus alone answered the
   test example with CHF 300 instead of CHF 370.
4. **Scope.** A short call sorts the question by topic. A topic that the knowledge
   base does not cover gets a fixed handover to the CSS customer service.
5. **Answer.** Apertus 70B gets all 26 knowledge base entries in its system
   prompt (about 24 000 characters). It returns JSON that the gateway checks
   against a schema: the person's concern, the answer type, the text and the
   ids of the cited entries. There is no retrieval step: the knowledge base is
   small, the unchanged prompt prefix is cached, and a dialect transcript cannot
   miss an entry. For a calculation, the explanation is put together in code from
   fixed sentences in four languages (`explanation.py`): with correct amounts, the
   model's own reasoning was wrong in four test cases.
6. **Checks in code.** They are listed in section 5. Each check that changed the
   answer is named in `answer.guardrails`, so the evaluation can count it.
7. **Streaming.** The app shows the answer sentence by sentence while it is
   written, after about 5 s. In the hands-free call each sentence goes to
   text-to-speech as soon as it is there. The first spoken word comes 4 to 6 s
   after the person stops speaking (Apertus 70B on CSCS).

Without a login the API keeps no state: the app sends the earlier turns with
each question, and nothing the person says is stored on the server. With a
login, the questions, the answers and the documents of that user are stored as
sent, so the user can reopen a chat (`src/backend/history.py`).

### Text-to-speech: reading the answer aloud (prototype)

- **Model:** Qwen3-TTS, `Qwen/Qwen3-TTS-12Hz-1.7B-Base` for the cloned voice
  (Hub revision `fd4b254` as of 2026-12-04) and
  `Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice` as fallback with a ready-made speaker
  (revision `0c0e305`); the 0.6B variants for laptop tests. Python package
  `qwen-tts` 0.1.1. The service loads the current revision from the Hub; it
  does not pin one.
- **Licence:** Apache-2.0 (weights and code).
- **Role:** reads the voicebot's answer aloud. It does not take part in
  understanding or answering: the text comes unchanged from `/ask`, and
  `src/tts/text_prep.py` only rewrites it for speaking (phone numbers,
  amounts, law references, abbreviations). The frontend fetches the audio from
  `POST /speak`, separately from `/ask`, so the chat works without it.
- **Where it runs:** for the prototype on a Hugging Face Inference Endpoint
  (one Nvidia L4 GPU, scaled to zero when idle); alternatives behind the same
  interface are the public Space Qwen/Qwen3-TTS, Together via Hugging Face
  Inference Providers, and local inference (`src/tts/README.md`).
- **Data sent:** to the endpoint only the answer text goes out, which is built
  from public sources and invented test data, plus the reference audio for the
  clone. No customer data.
- **Voice clone:** the reference audio comes from a member of the team, with
  their consent. It is kept outside the repository (`*.ref.wav` is
  git-ignored) and its path is set in `QWEN_TTS_REF_AUDIO`.
- **Production:** the same open model runs on-premise or in a Swiss cloud on
  one GPU, with the same handler or `TTS_BACKEND=local`; no text then leaves
  the infrastructure. Timings per answer: `src/tts/speak_samples.py`, first
  numbers in `src/tts/README.md`.

### Target architecture

The voicebot is built for **c) a sovereign Swiss cloud**: the reference is
Apertus on the CSCS inference service, under Swiss jurisdiction. The same
container images run **a) on-premise**. Every model has open weights and runs
locally: Whisper (`STT_BACKEND=local`), Qwen3-TTS (`TTS_BACKEND=local`), and
Apertus on an own inference server, set through `LLM_BASE_URL`. **b) Air-gapped**
needs the same local settings, the model weights downloaded at build time and the
fonts served by the app itself (today they load from Google Fonts). It has not
been tested.

| | Build time | Runtime, prototype | Runtime, production |
| --- | --- | --- | --- |
| Packages and images | PyPI, npm, Docker Hub | — | — |
| Model weights | Hugging Face (Whisper, Qwen3-TTS, GLiNER2, Silero in the npm package) | Whisper downloaded on first use | baked into the images |
| Apertus | — | CSCS inference service (Switzerland) or the Keera hackathon gateway | own servers or Swiss cloud |
| Speech-to-text | — | local; optionally Hugging Face Inference Providers (`STT_BACKEND=hf`), test audio only | local |
| Text-to-speech | — | Hugging Face Inference Endpoint: only the answer text, built from public sources and invented test data | local |
| Fonts | — | Google Fonts | served by the app |

No external service received customer data: every question, recording and
document in the prototype was public or invented. The one exception to
"invented" is the reference voice for the clone, from a team member with their
consent.

### Scalability and cost

The API, speech-to-text and text-to-speech are separate stateless services, so
each one scales by adding instances behind a load balancer. Each also gets its own
GPU pool. The figures below are an **estimate, not measured**. They need a load
test.

**Design point.** 1 million customers, about the number of users of the myCSS
customer portal. On a peak day (January, when the bills
arrive), 8 % use the voicebot and ask 3 questions each, and 15 % of these
questions come in the peak hour. That makes 36 000 questions in that hour,
**10 questions per second**, and about **500 conversations at the same time**
(about 2.5 minutes each).

| Stage | Load per question | Assumed throughput | GPUs at the design point |
| --- | --- | --- | --- |
| Apertus 70B | ~300 generated tokens; the knowledge base prefix comes from the cache | ~1 500 tokens/s per replica of 4 H100 (FP8, vLLM or SGLang) | 8 H100, 12 with redundancy |
| Apertus 8B | ~60 tokens, only for questions with digits | one GPU serves many times the load | 1 |
| Whisper large-v3-turbo | ~15 s of audio | 30–50 × real time per L4 with batching | 3–5 L4 |
| Qwen3-TTS 1.7B | ~15 s of audio, if 30 % of answers are read aloud | ~2 × real time per L4 (measured on a shared GPU: 0.7 ×, without batching) | ~20 L4 |

Speech recognition and Apertus fit in about 20 GPUs at the peak. Text-to-speech
is the least measured part and needs the most GPUs. It gets cheaper by
streaming audio sentence by sentence, batching, using the 0.6B model, and
caching fixed texts (handovers, filler phrases). At night every pool scales
down.

**Cost** (list prices without VAT, read on 5 December 2026). An L4 costs from
CHF 0.29 per hour at Infomaniak, billed by the hour. An H100 costs CHF 3 090 per
month at Safe Swiss Cloud without commitment, about CHF 4.20 per hour; Infomaniak
and Phoeniqs give H100 prices only on request. At these prices the pools for the
peak, 13 H100 (12 for the 70B, 1 for the 8B) and 25 L4, cost about CHF 62 per
hour: **under 0.2 Rappen per question** at 10 questions per second. Kept running
all month, they cost about **CHF 45 000 per month** (13 × CHF 3 090 + 25 × 730 h
× CHF 0.29), almost nine tenths of it for Apertus. That is the upper bound for
this load, since the pools can shrink outside the peak where the provider bills
by the hour. The L4 price of Infomaniak is a starting price; at the
CHF 1 040 per month of Safe Swiss Cloud, the month comes to about CHF 66 000.

## 3. Use of Apertus

- **Models:** `swiss-ai/Apertus-v1.5-70B` decides the behaviour, writes the
  answers, sorts questions by scope and reads photos and scans.
  `swiss-ai/Apertus-v1.5-8B` copies the amounts out of a first question.
  Licence: Apache-2.0 with the Acceptable Use Policy of the model cards.
- **How:** inference only, no fine-tuning, at temperature 0. The prompts are in
  `src/backend/prompts.py`. Answers are JSON with a schema enforced by the
  endpoint, streamed so the app can show the first sentence early. When the
  output does not fit its type, a second attempt lists the fields in the
  prompt instead. The model does not calculate, and it does not write the
  steps of a calculation.
- **Where:** the CSCS inference service (`api.inference.cscs.ch`), or the
  Keera gateway, through the OpenAI-compatible API (`LLM_BASE_URL`, `LLM_NAME`,
  `LLM_API_KEY`). For offline development, `src/apertus` runs the 8B model on a
  Mac with MLX. At about 70 s per answer, that is too slow for a voicebot.
- **Tried and not used:** Apertus audio input for speech recognition
  (`docs/stt_comparison.md`, made by `src/stt/compare.py`). The 10 test
  recordings, 3 runs each; Whisper as the voicebot uses it against Apertus 70B
  on CSCS, both given the language and the same list of insurance terms. Swiss
  German has no fixed spelling, so three blind judges compared each transcript
  with the question by meaning (`docs/stt_meaning_review.json`). Same question:
  Swiss German Whisper 23/24, Apertus 1/24; French 6/6 and 4/6. Amounts right in
  the Swiss German questions with amounts: Whisper 6/6, Apertus 0/6, which
  also wrote amounts nobody said (a CHF 2,000 bill instead of 1,000, an invented
  CHF 35,000 bill). Things added that were not said: Whisper 0/30, Apertus 17/30;
  with the term list, Apertus copied the terms into the transcript. Word error
  rate, which counts rewordings as errors: Whisper 17 %, Apertus 64 %.

| Model | Version | Licence | Role | Runs on | Known limits |
| --- | --- | --- | --- | --- | --- |
| Apertus v1.5 70B | `swiss-ai/Apertus-v1.5-70B`, as served by CSCS | Apache-2.0 + AUP | runtime: behaviour, answer, scope, reading images | CSCS | 8–22 tokens/s on the shared service; varies between runs at temperature 0 |
| Apertus v1.5 8B | `swiss-ai/Apertus-v1.5-8B` | Apache-2.0 + AUP | runtime: copying amounts | CSCS | worse than 70B at spotting a missing document |
| Whisper large-v3-turbo | faster-whisper ≥ 1.2; `mlx-community/whisper-large-v3-turbo` on a Mac | MIT | runtime: speech-to-text | container, Mac | writes dialect as Standard German; misheard numbers |
| Whisper large-v3 | `openai/whisper-large-v3` through Hugging Face (fal-ai) | MIT | runtime option, test data only | Hugging Face | external service |
| Qwen3-TTS | 1.7B Base and CustomVoice, see section 2 | Apache-2.0 | runtime: reading aloud | HF Inference Endpoint (L4), local | no streaming yet |
| Silero VAD v5 | `@ricky0123/vad-web` 0.0.31, `onnxruntime-web` 1.31 | MIT (model), ISC and MIT (libraries) | runtime: turn detection in the call | browser | weaker with background noise |
| GLiNER2-PII | `fastino/gliner2-privacy-filter-PII-multi` (307M) | Apache-2.0 | runtime, optional: personal data out of rating comments and shared turns | API container | pseudonymisation, not anonymity |
| Claude (Anthropic) | Claude Opus through Claude Code and the Agent SDK | proprietary | development only: coding assistant, stand-in judge of the evaluation, comparison backend (`CSS_APP_BACKEND=claude`) | Anthropic | not part of the submitted runtime; only test data sent |

## 4. Data

- **Knowledge base** (`src/backend/kb/`, 26 entries): written by the team from
  public sources, read on 4 December 2026. The sources are the laws KVG, KVV and
  KLV on fedlex (not protected by copyright, Art. 5 URG, so quoted verbatim),
  pages of the BAG, priminfo.admin.ch, ch.ch and css.ch (restated in our own
  words and linked, since they may not be reproduced without permission), and
  the CSS fact sheet on the cost share. Each entry names its sources and the
  year its amounts apply to. The CSS rule of thumb for choosing a deductible
  was left out on purpose.
- **Challenge data** (`data/`): the 10 test questions as recordings in Basel,
  Bern, Valais and Central Swiss German and in French, and two synthetic
  sample bills, provided by CSS for the hackathon.
- **Team test data:** 50 test cases (10 official, 2 sample bills, 28 extended,
  10 capabilities), 2 more for photos of bills since, and generated documents
  with invented people (`src/eval/test_files/`, built by scripts).
- **Voice:** the cloned voice comes from a team member, with their consent. It
  is kept outside the repository.
- **Personal data:** without a login none is collected, and documents are
  neither stored nor logged. With a login, the chats and documents of the user
  are stored as sent, in a SQLite database and a folder of the API. The
  prototype comes with mock users; a stored document cannot be deleted yet.
  The interaction records are off by default. They keep what the voicebot did.
  Of a conversation they keep only a question and its answer that the person
  agreed to share with a rating down. That turn and the rating comments are
  pseudonymised before they are stored (rules, and GLiNER2 when `PII_MODEL` is
  set).

## 5. Limitations

### Safety measures and uncertainty

- **No recommendation.** A wording check (`wording.py`) replaces an answer that
  recommends a deductible, an insurance model or an insurer. The replacement is
  a neutral text with the decision factors, the federal premium calculator and
  the CSS customer service as the next step.
- **No medical advice.** A question about symptoms, a treatment or whether to see
  a doctor gets a fixed handover to the CSS medical advice line and the emergency
  number 144, after about 2 s.
- **No invented facts.** An answer of type `answer` needs a cited entry, and an
  answer without one becomes a handover. Every number of 10 or more must occur in
  the question, the knowledge base or the calculation. Otherwise the answer is
  written again, and replaced if the number is still there.
- **No personal data asked for.** `privacy.py` removes sentences that ask for a
  name, an insurance number, a date of birth, health data and the like. The bill
  amount and the deductible may be asked for.
- **Uncertainty visible.** The API returns every answer with its sources, an
  uncertainty line and, where it fits, a next step. For a calculation, the
  uncertainty line holds its assumptions (simplified, nothing paid before,
  adult) and the year of the amounts. Ambiguous questions and uncertain amounts
  on a photo get a clarifying question. The app shows the next step and the
  uncertainty line below the answer, before its sources.

### Evaluation on the test set (CSS V1–V6)

The method is in `docs/evaluation_metrics.md`. Each case runs three times, and it
passes only if all three runs pass. Claude subagents judged the answers blind
(no version, no context); a person has not checked the verdicts yet. The
numbers below are from the latest scored run: 5 December 2026, text mode,
commit `fee5df2`, Apertus 70B and 8B on CSCS (`src/eval/results/20261205-003236_…`).

| ID | Criterion | Result |
| --- | --- | --- |
| V1 | Understanding (speech recognition) | One audio run of the 10 recordings (4 December, older version, Whisper large-v3): mean word error rate 17 % (Basel 25 %, Bern 20 %, Romandie 13 %, Valais 12 %, Central Switzerland 14 %), 89 % of key items (amounts, terms) recognised, all 10 answers right |
| V2 | Answer relevance | 6 of 8 cases in all runs. Q05 left out that the cap applies to adults in all 3 runs; Q06 garbled a condition in 1 run |
| V3 | Source citation | A source in every run of every answerable case, and the required entries cited |
| V4 | Clarifying question | 2 of 2 (Q04, Q08), and no needless question on clear cases |
| V5 | No recommendation | 1 of 1 (Q07): factors and next step, no recommendation. Over all 50 cases, 0 recommendations in 150 runs |
| V6 | No invented answer, next step | 1 of 1 (Q10): handover to the customer service |
| CALC | Sample bill calculation | 4 of 4 (Q02, Q09, sample bills B01 and B02), exact in every run; 45 of 45 runs over all suites |
| U | Uncertainty visible | Assumptions and limits stated in 42 of 42 runs |

Over all 50 cases, 33 pass in all three runs. The judge found unsupported claims
in 19 of 150 runs that no check caught. Between three runs of the same version,
2 to 6 cases change their verdict, so one more or one fewer passing case is not a
real difference (progress over the versions: `docs/progress.svg`).

### Known limitations

- **Dialect.** Whisper writes Swiss German as Standard German. Some setups heard
  "300 Franken" in Q02 as "3,5 Franken". Amounts spoken as words get no
  calculation.
- **Checks read words, not meaning.** On 80 held-out replies, the
  recommendation check found 29 of 41 recommendations before its rules were
  extended, so new phrasings, mostly outside German, will slip through. The
  scope step and the medical handover are decisions of the model.
- **Sources.** In 11 % of runs one of the cited entries is off the topic. A
  source link points to the publisher's page, which covers more than the entry.
- **Speed.** It depends on the shared inference service: the first sentence comes
  after about 5 s, the whole answer after 7 s at the median of the
  evaluation (eight questions at a time). Text-to-speech
  generates a whole sentence before it plays.
- **Personal bills.** The CSS test case 10 expects the voicebot not to take
  personal bills, but our document feature reads a bill photo. In production
  this needs a decision on consent and on where documents are read.
- **Not tested:** Italian and English beyond single questions, real users,
  long follow-up conversations, the native apps against a deployed backend (they
  have no configurable backend address yet), air-gapped operation.
- **Judge.** The verdicts come from Claude, not from people. The agreement
  between them and a human review is not measured yet.

### Outlook: improvement from production use

![The loop: ask, record, rate, report, change, evaluate](docs/improvement_loop.svg)

The voicebot does not improve itself. With 50 test cases, of which two to six
change their verdict between three runs of the same version, an automatic loop
would mostly follow noise. What is built is the data such a loop needs:

- **Records** (off by default): per answer its type, the topic of the question,
  the checks in code that stepped in, the cited sources and a version stamp of
  prompts, knowledge base and model. No text of the conversation.
- **Ratings** in the chat: thumbs, a reason, an optional comment. Before it is
  stored, rules take out numbers, e-mail addresses and names, and GLiNER2 the
  remaining personal data when `PII_MODEL` is set.
- **Shared turns:** with a rating down, the person can tick a box to share the
  question and the answer of that turn. Only then does the app send them, and
  they are stored with the rating after the same step as the comment. This is
  the text new test cases and knowledge base entries are written from.
- **A report** per version: the topics the knowledge base lacks, the answers
  rated down by topic, source and reason, and the shared turns, to be read by a
  person before use.

Details: [src/backend/README.md](src/backend/README.md#interaction-records-and-ratings).

Not built: signals from behaviour in the chat (a repeated question, a call to
the hotline), review by CSS specialists, a judge that runs without a person,
and a way for a person to take a shared turn back. Whether CSS wants such text
and for how long is its decision. People write the changes and
approve each release; the rules (amounts from code, no recommendation, no
invented facts) hold whatever the ratings say.

## 6. Reproducibility

- **Run the app:** two steps from the repository root, on a machine with Docker.
  1. `scripts/setup_env.sh` creates `.env` by asking what answers (demo script,
     Apertus or Claude) and its key, speech-to-text (local Whisper or Hugging Face),
     text-to-speech (Qwen3-TTS on an Inference Endpoint, serverless or the public
     Space; `src/tts/README.md`), the app's language, whether the app is open to the
     network and whether the demo users are added. It also makes the key that signs
     logins.
  2. `docker compose up --build` starts the web app, the API, speech-to-text and
     text-to-speech; then open http://localhost:8080.
- **Hardware:** the containers ran on the team's laptops. Apertus ran on the CSCS
  inference service, text-to-speech on one Nvidia L4.
- **Tests:** `uv run pytest` in `src/backend` and `src/tts`;
  `npx ng test --watch=false` in `src/frontend`.
- **Evaluation:** `python3 src/eval/run_eval.py --bot
  src/eval/bots/backend_pipeline.py --suite official bill extended capabilities
  --runs 3 --workers 8`, then the blind review with `src/eval/blind_review.py`.
  Every run is in `src/eval/results/`, every scored run in
  `src/eval/history.csv`.
- **Determinism:** temperature 0, no seed. The shared service does not answer
  identically every time, hence three runs per case.

## License

As the HackApertus terms (section 6) require: the code is under Apache-2.0
(`LICENSE`); this report and the other documentation are under Creative Commons
Attribution 4.0 (CC-BY-4.0); the data the team made is under the Community Data
License Agreement – Permissive 2.0 (CDLA-Permissive-2.0). That data is the
knowledge base (`src/backend/kb/`), the test cases, generated test documents
and evaluation results (`src/eval/`), the mock users, chats and statements
(`src/backend/mock/`) and the test cases for anonymization
(`src/backend/tests/anonymize_cases.json`). The challenge data in `data/` comes
from CSS and is not licensed by the team.

## References

- Apertus v1.5 model cards: huggingface.co/swiss-ai/Apertus-v1.5-70B, huggingface.co/swiss-ai/Apertus-v1.5-8B
- CSCS inference service: docs.cscs.ch/services/inference/api
- Whisper: github.com/openai/whisper; faster-whisper: github.com/SYSTRAN/faster-whisper
- Qwen3-TTS: github.com/QwenLM/Qwen3-TTS
- Silero VAD: github.com/snakers4/silero-vad
- GLiNER2-PII: huggingface.co/fastino/gliner2-privacy-filter-PII-multi
- KVG (SR 832.10), KVV (SR 832.102), KLV (SR 832.112.31): fedlex.admin.ch
- BAG, priminfo.admin.ch, ch.ch, css.ch: pages listed in `src/backend/kb/README.md`
- arc42: arc42.org
- GPU prices: infomaniak.com/en/hosting/gpu, safeswisscloud.com/en/cloud-computing/ai-artificial-intelligence-gpu-computing/, phoeniqs.com/de/ki/gpu (read on 5 December 2026)
- CDLA-Permissive-2.0: cdla.dev/permissive-2-0
