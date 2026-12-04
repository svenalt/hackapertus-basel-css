# Apertus harness

Minimal code to talk to Apertus v1.5, copied from the team member's own project *Baudrier*
(MIT, see [LICENSE-baudrier](LICENSE-baudrier); source commit `ff8adb3`). No agent framework.

| File | What it does |
| --- | --- |
| `backends.py` | `LocalBackend`: Apertus v1.5 8B on Apple Silicon with mlx-lm (applies the chat template, parses `<\|tools_prefix\|>` tool calls, strips thinking). `RemoteBackend`: any OpenAI-compatible server (Keera gateway, Hugging Face). `make_backend()` reads the settings from the environment. |
| `agent.py` | `Agent`: system prompt + tools + the loop (tool calls until a final answer), with guards against broken tool calls, repeated calls, invented tool results and endless loops. |
| `convert_v15_to_mlx.py` | Extracts the text model from `swiss-ai/Apertus-v1.5-8B` and quantizes it to MLX 4 or 8 bit in `models/`. Audio and image input are dropped. |
| `tests/` | 29 tests with a fake model (no model or network needed). |

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q src/apertus/tests
```

## Choosing the model (environment variables from the template)

| Variable | Local (this Mac, nothing leaves it) | Remote (hackathon gateway) |
| --- | --- | --- |
| `LLM_BACKEND` | `local` (default when `LLM_BASE_URL` is unset) | `remote` (default when `LLM_BASE_URL` is set) |
| `LLM_NAME` | folder in `models/`, default `apertus-v1.5-8b-text-8bit` | default `apertus-v1-5-70b` (Keera); on CSCS `swiss-ai/Apertus-v1.5-70B` |
| `LLM_BASE_URL` | – | default `https://gateway.keera.ch/api/v1`; CSCS inference service: `https://api.inference.cscs.ch/v1` |
| `LLM_API_KEY` | – | the team key of that endpoint |

## Local models

The converted models are not in git (8 GB / 4.3 GB). To create them, accept the conditions on
<https://huggingface.co/swiss-ai/Apertus-v1.5-8B>, run `.venv/bin/hf auth login`, then:

```bash
.venv/bin/python src/apertus/convert_v15_to_mlx.py 8   # -> models/apertus-v1.5-8b-text-8bit (fewer mistakes)
.venv/bin/python src/apertus/convert_v15_to_mlx.py     # -> models/apertus-v1.5-8b-text-4bit (faster)
```

This is a text-only conversion of our own, not an official method. Measured locally: about
70 s per answer with the 8-bit model on our Mac, far too slow for a voicebot; the
8B-local setup is for offline development and the air-gapped scenario.

## Known behaviour (from Baudrier's experiments)

- Remote results are not exactly repeatable even at `temperature: 0` (shared server, batching).
- 70B through a shared server once wrote an invented tool result; the agent refuses such answers.
- Some servers reject tool calls with empty arguments in the history; the remote backend works around it.
