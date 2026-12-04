# TTS service: the voicebot reads its answers aloud

A small FastAPI service that turns an answer into speech with
[Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) (Apache-2.0). The frontend
fetches the audio from `POST /speak`, separately from `/ask`: if this service
is down or not configured, the chat still works; only the "Vorlesen" button
shows a short notice.

## Quick start

```bash
cd src/tts
uv sync                                  # Hugging Face backends and tests, no torch
uv run uvicorn api:app --port 8002       # reads .env at the repo root

curl -F language=de -F text="Der Selbstbehalt ist auf 700 Franken pro Jahr begrenzt." http://localhost:8002/speak --output test.wav
curl http://localhost:8002/health
```

With the backend and frontend running as well (`npm start` in `src/frontend`
forwards `/speak` here), every finished answer in the chat gets a "Vorlesen"
button. `docker compose up --build` at the repo root starts this service too.

## API

| Endpoint | Input | Output |
| --- | --- | --- |
| `POST /speak` | form fields `text` (1–2000 characters), `language` (`de`, `fr`, `it`, `en`) | `audio/wav`; headers `X-TTS-Backend`, `X-TTS-Model`, `X-TTS-Seconds` (processing time), `X-Audio-Seconds` |
| `GET /health` | – | active backend, model, voice (`clone` or `speaker`); `status: misconfigured` and `problem` when a setting is wrong |

Errors:

| Status | When | What the chat shows |
| --- | --- | --- |
| 422 | wrong language, empty or too long text | – |
| 503 | a setting is missing or wrong (`HF_TOKEN`, endpoint URL, reference audio); the message names it | "Vorlesen ist gerade nicht möglich." |
| 503 + `Retry-After: 60` | the backend is starting (endpoint scaled to zero) | "Die Stimme startet gerade. Bitte in einer Minute nochmals versuchen." |
| 502 | the backend failed or is not reachable, quota used up | "Vorlesen ist gerade nicht möglich." |

## Backends

`TTS_BACKEND` picks where Qwen3-TTS runs; all four have the same interface.

| `TTS_BACKEND` | Where | Voice clone | Cost | Use it for |
| --- | --- | --- | --- | --- |
| `hf_endpoint` (default) | your own [Inference Endpoint](#inference-endpoint) on a GPU | yes | per minute the GPU runs; nothing while scaled to zero | the demo |
| `hf_provider` | Together, serverless, through Hugging Face Inference Providers | no (only the 1.7B CustomVoice model is offered) | about $20 per million characters, billed to your HF account | quick test without an endpoint; fastest so far |
| `hf_space` | the public Space [Qwen/Qwen3-TTS](https://huggingface.co/spaces/Qwen/Qwen3-TTS) (ZeroGPU) | only with `HF_SPACE_ALLOW_CLONE=true` | free, within the daily ZeroGPU quota | trying voices out |
| `local` | this machine (CUDA, else Apple MPS, else CPU) | yes | – | offline tests, on-premise |

Notes from testing:

- **hf_space**: the Space asks for 90 s of GPU time per request. Without a token,
  the quota was used up after three answers ("You have exceeded your ZeroGPU
  quota"); with `HF_TOKEN` there is more. Its language list lacks Italian, so
  Italian is sent as `Auto` (the model detects it). Uploading the reference
  voice sends a real person's voice to a third-party Space, hence the opt-in.
- **hf_provider**: Hugging Face's client library has no text-to-speech helper
  for Together, so the service calls the router's OpenAI-style route
  `router.huggingface.co/v1/audio/speech` with the model
  `Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice:together`. The router answers raw PCM
  (16-bit, 24 kHz; it offers no WAV), which the service wraps into WAV. The
  older route `/together/v1/audio/speech` is refused. According to its response
  headers the router passes the request on through OpenRouter. Tried on
  2026-12-04: 7 s of German speech in 0.9 s. Together runs in the US: for
  testing only.
- **local**: needs the `local` extra (`uv sync --extra local`, pulls in torch
  and `qwen-tts`). Without CUDA the default model is 0.6B (about 2.5 GB
  download, float32 on MPS/CPU); with CUDA it is 1.7B in bfloat16.

## Voice

| Setting | Effect |
| --- | --- |
| `QWEN_TTS_REF_AUDIO` + `QWEN_TTS_REF_TEXT` | **Voice clone** with the Base model: the answers are read in the voice of the reference recording. |
| neither | **Ready-made speaker** with the CustomVoice model: `QWEN_TTS_SPEAKER` (default `Aiden`). |
| `QWEN_TTS_INSTRUCT` | Style instruction for the ready-made speaker (1.7B CustomVoice only). Unset: "Speak German like a native speaker from Switzerland talking to a customer on the phone: natural, warm and conversational ... not like reading a text aloud" (the target language is filled in; chosen by ear: it sounded more human than a "calm, professional" instruction). `off` sends none. |
| `TTS_SPEED` | Speaking speed for every backend, e.g. `1.2` = 20 % faster (0.5–2.0, default 1.0). Applied after synthesis by time-stretching (WSOLA) at the same pitch, because the model does not follow tempo instructions reliably: asking for a brisk pace shortened the audio by only 3 % on average (3 runs each). |
| `QWEN_TTS_MODEL` | Model size, by naming either variant: `Qwen/Qwen3-TTS-12Hz-0.6B-Base` or `...-1.7B-...`. Base or CustomVoice always follows from the voice. |

The nine speakers are `Vivian`, `Serena`, `Uncle_Fu`, `Dylan`, `Eric` (native
Chinese), `Ryan`, `Aiden` (English), `Ono_Anna` (Japanese) and `Sohee` (Korean).
None is a native German, French or Italian speaker. The default style
instruction asks for native pronunciation, which reduces the accent but may not
remove it; the clone of a team member's voice sounds most natural. Female voices:
`Serena` (warm, gentle), `Vivian` (bright), `Sohee` (warm), `Ono_Anna` (playful).

### Recording the reference voice

1. **Consent first.** It is a real person's voice: only with their explicit
   consent, and only for this project.
2. Record 5–10 seconds of calm, clear speech in a quiet room, in the
   language the bot speaks most (German). Save it as WAV (mono, 16 kHz or
   more) **outside the repository**, e.g. `~/voices/team.ref.wav`. Files named
   `*.ref.wav` are git-ignored as a second safeguard.
3. Write down exactly what is said in it.
4. In `.env`:
   ```
   QWEN_TTS_REF_AUDIO=/absolute/path/to/team.ref.wav
   QWEN_TTS_REF_TEXT=Exactly what is said in the recording.
   ```
5. `curl http://localhost:8002/health` should show `"voice": {"mode": "clone", ...}`.
   Only the file name is shown, never the path.

## Inference Endpoint

The custom handler in [hf_endpoint/](hf_endpoint/) runs Qwen3-TTS on a
Hugging Face GPU. You create the endpoint once in your own account:

1. **Token.** On [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens)
   create (or extend) a fine-grained token that may write to your repos and
   call your Inference Endpoints. Put it in `.env` as `HF_TOKEN`.
2. **Repository for the handler.** Create a private model repository, e.g.
   `<your-user>/qwen3-tts-endpoint`, and upload the two files of
   `src/tts/hf_endpoint/` into its root:
   ```bash
   cd src/tts
   uv run hf upload <your-user>/qwen3-tts-endpoint hf_endpoint . --private
   ```
   (or "Files and versions" → "Add file" → "Upload files" on the web). The
   repository holds only `handler.py` and `requirements.txt`; the weights are
   loaded from the Qwen model pages when the endpoint starts.
3. **Create the endpoint.** On [endpoints.huggingface.co](https://endpoints.huggingface.co)
   click "New" and pick that repository.
   - **Hardware:** GPU, **Nvidia L4** (24 GB). Choose a European region if offered.
   - **Container:** the default (Inference Toolkit); it finds `handler.py` by itself.
   - **Autoscaling:** minimum replicas **0**, i.e. **Scale to zero** after
     15 minutes without requests. Then the GPU costs nothing while idle.
   - **Security:** Protected (requests need your token).
   - **Environment variables (optional):** `QWEN_TTS_PRELOAD=Qwen/Qwen3-TTS-12Hz-1.7B-Base`
     is the default. Add `,Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice` if you also
     want the ready-made speakers without a delay on first use.
   - The hourly price is shown in the hardware selection; you pay per minute
     while the endpoint runs.
4. Click "Create". The first start takes several minutes (installing
   `qwen-tts`, downloading about 4 GB of weights). Wait for "Running".
5. Copy the **Endpoint URL** into `.env`:
   ```
   TTS_BACKEND=hf_endpoint
   HF_TTS_ENDPOINT_URL=https://xxxxxxxx.eu-west-1.aws.endpoints.huggingface.cloud
   ```
6. Start the service and test it (curl above, or `uv run python speak_samples.py`).

**Cold start:** after the idle time the endpoint scales to zero. The next
request wakes it; until it is ready (a few minutes) `/speak` answers 503 with
`Retry-After`, and the chat shows that the voice is starting. Before a demo,
send one request a few minutes ahead, or set the minimum replicas to 1 for
the duration of the demo (and back to 0 afterwards).

## Text preparation

[text_prep.py](text_prep.py) rewrites the answer before it is read, for all
four languages (tests: [tests/test_text_prep.py](tests/test_text_prep.py)):

| Written | Spoken (de) |
| --- | --- |
| `24/7` | rund um die Uhr (fr: 24 heures sur 24, it: 24 ore su 24) |
| `+41 58 277 77 77`, `0844 277 277` | digit by digit, a pause between groups: "plus 4 1, 5 8, 2 7 7, 7 7, 7 7" |
| `CHF 300`, `300 CHF`, `Fr. 15.–`, `CHF 1'234.50` | 300 Franken, 15 Franken, 1234 Franken 50 |
| `10 %` | 10 Prozent |
| `KVG Art. 64 Abs. 2` | KVG Artikel 64 Absatz 2 (fr: article, alinéa; it: articolo, capoverso) |
| `z. B.`, `d. h.`, `bzw.`, `ca.` … | zum Beispiel, das heisst, beziehungsweise, circa … |
| Markdown, links, URLs | plain sentences; links keep their text, URLs their domain |
| `Franchise`, `Wahlfranchise`, `Franchisen` | Fronschies, Wahlfronschies, Fronschiesen: said the French way, as in Switzerland, not like the English "franchise" (de only; the chat still shows "Franchise") |

## Sample answers and timings

```bash
uv run python speak_samples.py              # service must be running
uv run python speak_samples.py --wait 600   # endpoint scaled to zero: wait for it
```

Reads three sample answers (de, fr, it), saves them to `src/tts/samples/`
(git-ignored) and prints a table for the technical report. Measured on
2026-12-04 with `hf_space` (ZeroGPU A10G, anonymous, speaker `Aiden`, 1.7B
CustomVoice):

| Language | Characters | Request (s) | Audio (s) | Real-time factor |
| --- | ---: | ---: | ---: | ---: |
| de | 236 | 33.9 | 23.3 | 1.45 |
| fr | 160 | 21.4 | 15.3 | 1.39 |
| it | 152 | 15.3 | 11.0 | 1.39 |

Real-time factor = request time / audio length. The whole answer is
generated before playback starts (no streaming yet), so on a shared ZeroGPU the user
waits longer than the answer lasts. A dedicated L4 should be faster; measure
it with the same script once the endpoint runs.

## Tests

```bash
uv run pytest
```

All backends are tested against fakes (HTTP mock transport, a fake Space
client, a fake `qwen_tts` model): no network, no model download, no token.

## Limitations

- No streaming: the first sound comes only after the whole answer is generated.
- `/speak` has no API key; anyone who can reach it spends your endpoint time
  or provider credit. Keep it behind the frontend's proxy.
- The local backend in Docker is not included (the image would be many GB);
  run it with `uv` on a machine with a GPU.
