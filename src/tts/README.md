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

## Swiss German voice

`TTS_GERMAN=schweizerdeutsch` reads German answers with
[Orpheus](https://huggingface.co/canopylabs/3b-de-ft-research_release) (3B, German)
and the Swiss German adapter
[griffing52/orpheus-swiss-german-lora](https://huggingface.co/griffing52/orpheus-swiss-german-lora).
French, Italian and English stay with `TTS_BACKEND`, because the adapter speaks
only (Swiss) German. `TTS_GERMAN=hochdeutsch` (or empty) switches back. The
setting is read when the service starts: restart it after a change.

| Setting | Effect |
| --- | --- |
| `TTS_GERMAN` | `hochdeutsch` (default) or `schweizerdeutsch` |
| `ORPHEUS_BACKEND` | `mlx`: the GPU of an Apple-silicon Mac ([below](#on-a-mac-with-mlx)); `hf_endpoint` (default): your own Inference Endpoint; `local`: this machine with PyTorch, about 5 s per second of speech |
| `ORPHEUS_MLX_BITS` | with `mlx`: `3` (default) or `4` |
| `ORPHEUS_MLX_MODEL` | with `mlx`: folder of the prepared model (default: in the Hugging Face cache) |
| `HF_ORPHEUS_ENDPOINT_URL` | URL of the Orpheus endpoint (uses `HF_TOKEN`) |
| `HF_TTS_TOKEN` | token for the Qwen voice (every other language), when it is not `HF_TOKEN`; Orpheus keeps `HF_TOKEN` |
| `ORPHEUS_VOICE` | Orpheus speaker: `tara` (default), `leah`, `jess`, `leo`, `dan`, `mia`, `zac`, `zoe` |

`/health` then shows `"german": "schweizerdeutsch"` and a `swiss_german` block;
the header `X-TTS-Backend` of a German answer is `orpheus_endpoint` or `orpheus_local`.

No Inference Provider offers the model, and the public demo Space was not
running when checked (2026-12-05), so it runs on an endpoint of your own:

1. Accept the terms of the base model `canopylabs/3b-de-ft-research_release`
   (if the page asks for it) with the account of your `HF_TOKEN`.
2. Upload the handler to a private model repository:
   ```bash
   cd src/tts
   uv run hf upload <your-user>/orpheus-swiss-endpoint orpheus_endpoint . --private
   ```
3. Create the endpoint from that repository as in [Inference Endpoint](#inference-endpoint)
   (Nvidia L4, scale to zero, protected). Add the environment variable
   `HF_TOKEN` (a read token) if the base model is gated.
4. Put the URL into `.env` as `HF_ORPHEUS_ENDPOINT_URL` and set `TTS_GERMAN=schweizerdeutsch`.

### On a Mac with MLX

Orpheus is a 3B language model that writes about 82 audio tokens per second
of speech. With PyTorch on the Mac's GPU (`local`) it makes 15–20 a second,
five times slower than speaking. [orpheus_mlx_tts.py](orpheus_mlx_tts.py) runs
it with Apple's MLX instead:

```bash
cd src/tts
uv sync --extra orpheus --extra mlx
uv run python orpheus_mlx_convert.py      # once: merge the adapter, convert, 3-bit (~1.5 GB)
# .env: TTS_GERMAN=schweizerdeutsch, ORPHEUS_BACKEND=mlx
uv run --extra orpheus --extra mlx uvicorn api:app --port 8002
```

What makes it fast enough:

- **Quantized** to 3 bits (4 with `--bits 4`): less memory to read per token, which limits the speed.
- **Only audio scores:** the model scores just the ~28 700 audio tokens instead of
  all ~157 000 tokens (its output layer sliced to them).
- **Decoded while written:** SNAC decodes blocks of frames while the model goes
  on writing in its own thread (MLX ties its GPU streams to one thread, so one
  thread loads the model and runs every generation).
- **In order:** one text at a time, in the order asked; the conversation asks for
  all sentences of an answer as they are written, 50 ms apart so they arrive in
  order, and the first is ready first (`ordering.py`).
- **Short pieces:** a sentence longer than 80 characters is read in pieces cut
  after commas (at least 30 characters each), so the first sound comes sooner;
  the frontend (`speechPieces` in `speech-queue.ts`) and `/speak` cut the same
  way, and the full stop of a date ("1. Januar") ends no sentence.
  Short texts such as the filler phrases are cached after the first time.
  The conversation starts reading only once the answer is complete (the backend
  may still replace it; its sentences are then cancelled and a cancelled text
  is skipped when its turn comes, so the valid ones do not wait). Because this
  voice is slower than speech, it also waits until the remaining sentences
  should be ready before their turn (`SpeechQueue.ready()` in the frontend): a
  longer pause at the start instead of pauses between sentences.
- **Replay from the conversation:** the "Vorlesen" button sends the whole answer;
  when its sentences were already spoken in the call, the audio is joined from
  the cached sentences (a short pause between them) instead of made again, so a
  replay starts at once.

Measured on 2026-12-05 on an Apple M5 (16 GB), three German sentences of 2–4 s,
checked by reading them back with Whisper (`src/stt`):

| Variant | Seconds of work per second of speech | Whisper heard |
| --- | ---: | --- |
| PyTorch on MPS (`local`) | ~5 | – |
| MLX 4-bit, before the changes above | 1.73 | – |
| MLX 4-bit (`--bits 4`, `ORPHEUS_MLX_BITS=4`) | 1.3 | all three sentences word for word |
| MLX 3-bit (default) | 1.1 | "Grüezi, hier kann ich Ihnen helfen" for "wie kann ich" |

The model alone writes 66 tokens a second at 4 bits, so it stays somewhat
slower than speech: in the conversation the next sentence may follow after a
short pause.

How the handler works ([orpheus_endpoint/handler.py](orpheus_endpoint/handler.py)):
the prompt is `voice: text` in Orpheus's framing tokens; the generated audio
tokens are SNAC codes, decoded by `hubertsiuzdak/snac_24khz` to 24 kHz. Orpheus
stops after a bounded number of audio tokens, so text longer than about 220
characters is read in sentence groups that are joined with a short pause.
`ORPHEUS_BACKEND=local` runs the same file in this process (CUDA, else Apple
MPS in float16, else CPU; the first load downloads about 7 GB).

Limitations: the answers are written in Standard German, and the adapter was
trained on Swiss German transcripts written as spoken. It reads Standard German
text with a Swiss voice and accent; real dialect would need the answer
translated into written Swiss German first. Untested on a GPU from here: the
token handling is tested (`tests/test_orpheus.py`), the generation itself only
on the endpoint. The model card names no license; check it and the base
model's before using it beyond trying it out.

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

- No streaming: the first sound of a sentence comes only after the whole sentence is generated.
- `/speak` has no API key; anyone who can reach it spends your endpoint time
  or provider credit. Keep it behind the frontend's proxy.
- The local backend in Docker is not included (the image would be many GB);
  run it with `uv` on a machine with a GPU.
