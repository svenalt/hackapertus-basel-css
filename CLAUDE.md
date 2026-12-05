# Project: Hack Apertus Basel — CSS voicebot

- The interface should look like the myCSS app and use Angular Material.
- No secrets or machine-specific paths or settings in the repo.

Where the information is:

| Topic | File |
| --- | --- |
| Submission requirements, template layout, environment variables | `README.md` |
| Challenge, deliverables, evaluation, ethical and legal rules | `challenge_description.md` |
| CSS tech stack | `docs/css_tech_stack.md` |
| CSS evaluation criteria | `docs/css_evaluation.md` |
| Test questions and sample bills | `data/`, described in `data/data_description.md` |
| Architecture, evaluation, limitations | `technical_report.md` |
| Technical report as the PDF of the submission (A4, at most 6 pages before the references, which start a page of their own) | `scripts/report_pdf.py`: `uv run scripts/report_pdf.py` writes `NoRiskNoPrompt_Report.pdf` at the repo root and says how many pages it has |
| Frontend code (Angular SPA) | `src/frontend/`; pages in `src/app/pages/`, chat in `pages/assistant/` (backend call, reading the event stream: `assistant-api.ts`, rating of an answer: `rating-sheet/`, voice messages: `recorder.ts`, reading aloud: `speech-api.ts`, hands-free conversation: `conversation.ts` with its bar `call-bar.ts`, turn detection `vad.ts` (fallback `energy-vad.ts`), sentences made while the answer is written and read in order once it is final, long ones in pieces cut after commas, `speech-queue.ts`, `player.ts`) |
| Frontend design (exported screens S1–S6 of the KI-Assistent) | `src/frontend/design-guidelines/`, see its `README.md` |
| Frontend commands: install, run, build, test | `src/frontend/README.md` |
| Backend API (FastAPI): `/ask` contract, `/ask/stream` (the same answer in events, used by the chat; `spoken=true` for the phone call), run, configuration | `src/backend/README.md`; entry `app.py`, answers `pipeline.py`, language model calls (backend choice, gateway, Claude) `llm.py`, response shapes `schemas.py`, prompts `prompts.py`, uploaded documents to text `documents.py`, calculation `calculator.py`, its steps as text `explanation.py`, amounts of a statement of benefits `statement.py`, several documents of one question calculated together `combine.py`, knowledge base `kb/` read by `knowledge.py`, checks for recommendations `wording.py` and questions for personal data `privacy.py`, users and login `auth.py`, database tables `models.py` and connection `db.py`, stored chats and documents `history.py`, mock users, chats and statements, with their scripts and logins, `mock/` (see its `README.md`), demo answers `demo.py`, interaction records and ratings `interactions.py`, anonymization before a text is stored (rules and GLiNER2, `PII_MODEL`) `anonymize.py` with its test cases `tests/anonymize_cases.json`, quality tests against the model `eval_testset.py`, `eval_scope.py`, `eval_small_model.py`, tests `tests/` |
| Speech-to-text service | `src/stt/`; entry `api.py`, Whisper backends `whisper_stt.py` (local), `mlx_stt.py`, `hf_stt.py`, vocabulary prompts `stt_prompts.py`; comparison with Apertus audio input (`apertus_stt.py`) in `docs/stt_comparison.md`, made by `compare.py`, judged by meaning by blind judges in `docs/stt_meaning_review.json` |
| Text-to-speech service (Qwen3-TTS, `POST /speak`, Inference Endpoint setup; Swiss German voice with Orpheus, `TTS_GERMAN`) | `src/tts/README.md`; entry `api.py`, backends `*_tts.py` (Swiss German `orpheus_tts.py`, on a Mac `orpheus_mlx_tts.py` prepared by `orpheus_mlx_convert.py`), order of generations and cache of short texts `streaming.py`, text for speaking `text_prep.py`, endpoint handlers `hf_endpoint/` (Qwen) and `orpheus_endpoint/` (Orpheus) |
| Apertus harness (local MLX / remote gateway backends, agent loop) | `src/apertus/`, see its `README.md` |
| Evaluation against the CSS criteria: metrics, test cases, how to run, progress curve | `docs/evaluation_metrics.md`; code `src/eval/`, entry `run_eval.py`, blind review `blind_review.py`, test cases `test_cases*.json` |
| Improving the voicebot from its use: what is recorded (`INTERACTION_LOG_DIR`), ratings (`POST /feedback`), a question and answer shared with a rating, anonymization of both (`PII_MODEL`), report | `src/backend/README.md` (Interaction records and ratings); report `scripts/interaction_report.py`; loop diagram `docs/improvement_loop.svg` |
| Screenshots of the myCSS app login screen | `screenshots/` |
| Whole app in containers (frontend, API, speech-to-text, text-to-speech): `docker compose up --build` | `docker-compose.yml`; explained in `src/backend/README.md` (Run). With the iOS simulator too (Mac with Xcode): `scripts/start.sh` |
| Settings and keys: `scripts/setup_env.sh` creates the git-ignored `.env` at the repo root from `.env.example` | `.env.example`; script described in `README.md` (Environment); backend variables in `src/backend/README.md` |
| Pitch animation (1 min 49 s: how a customer uses the app, how an answer is produced, evaluation, where it runs): open in a browser, keys and scene lengths in the comment at its top | `docs/pitch_animation.html` |
| Pitch deck (English, 10 slides, made from a page: a PDF for the submission and one HTML file to present from in a browser, whose phones play recordings of the real app; a 7-minute pitch, so few words on a slide and the rest in the speaker notes, which name the source of each number): how to build, present and change it | `docs/deck/README.md`; words and notes `content.js`, slides `deck.html`, PDF and HTML file `render.mjs`, clips of the app `clips.mjs`; output `docs/pitch_deck_en.pdf`, `docs/pitch_deck_en.html` |
| Earlier pitch deck (5 slides, PowerPoint; speaker notes name the source of each number) | `docs/pitch_deck.pptx` (German), `docs/pitch_deck_en.pptx` (English, replaced by the PDF above) |
| Demo video (under 2 min: the real app, screen and voice, recorded by a script against the running backend; few words on the screen, one statement per scene with a number that proves it; a count of the CSS criteria the recordings show; English narration from OpenAI speech): how to build and change it, the rules and the sources of the numbers on the screen, the local user its logged-in takes need | `docs/video/README.md`; spoken and typed text `narration.json`, voices `voice.mjs`, recording of the app `shots.mjs`, data for the page `data.mjs`, the video as a page `demo_video.html`, file `render.mjs`; output in the git-ignored `docs/video/build/` |
| Ideas not developed yet | `IDEAS.md` |

Update this map when you add, move or remove a folder or an entry-point file.

Checks to run after changing code:

| Part | Tests | Type check / build | Lint |
| --- | --- | --- | --- |
| Backend (`src/backend`) | `uv run pytest` | none configured | none configured |
| Frontend (`src/frontend`) | `npx ng test --watch=false` | `npm run build` | none configured |
| Scripts (`scripts/`), from the repo root | `uv run --no-project --with pytest pytest scripts/tests` | none configured | none configured |
| Text-to-speech (`src/tts`) | `uv run pytest` | none configured | none configured |
