# Voicebot API

One HTTP endpoint for questions as text or audio. Speech recognition and answer
generation live in [pipeline.py](pipeline.py) and are placeholders for now; the
request and response shapes in [schemas.py](schemas.py) are the contract for the
frontend.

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
| `language` | no | `de`, `fr`, `it` or `en`: the user's app language. Speech recognition then expects this language and gets its vocabulary prompt; detected from the audio if not given |
| `session_id` | no | Links a follow-up answer to an earlier clarifying question |

Header `X-API-Key` is required when `API_KEY` is set.

```bash
curl -F text="Was ist der Unterschied zwischen Franchise und Selbstbehalt?" http://localhost:8000/ask
curl -F audio=@../../data/01_basel_frage01.wav http://localhost:8000/ask
```

```json
{
  "input_type": "audio",
  "transcript": {"text": "Guten Tag, ich rufe an, weil ...", "language": "de"},
  "answer": {
    "text": "...",
    "type": "answer",
    "sources": [{"title": "...", "url": "https://...", "excerpt": "..."}],
    "uncertainty": "...",
    "next_step": null
  },
  "timings": {"stt_seconds": 4.2, "answer_seconds": 3.1, "total_seconds": 7.3}
}
```

`answer.type` is one of `answer`, `clarify`, `refuse` (no personal
recommendation, but factors and a next step) or `refer` (handover), matching the
expected behaviours in [data/data_description.md](../../data/data_description.md).

Errors: `401` wrong or missing API key, `413` audio too large, `422` invalid input
or undecodable audio, `502` speech-to-text service unreachable or too slow.

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `STT_URL` | unset: placeholder transcript | Base URL of the STT service in [src/stt](../stt) |
| `API_KEY` | unset: no check | Required `X-API-Key` header on `/ask` |
| `CORS_ORIGINS` | `*` | Comma-separated frontend origins |
| `MAX_AUDIO_MB` | `15` | Upload limit for audio |

## Scaling

The API keeps no state in the process, so it scales by running more containers
behind a load balancer. Conversation state for `session_id` belongs in a shared
store. Speech recognition runs as its own service (`STT_URL`) so it can get its
own GPU pool, and Apertus inference runs behind the gateway.
