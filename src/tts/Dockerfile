# Text-to-speech service. Usually started by docker compose at the repo root; alone, from src/tts:
#   docker build -t voicebot-tts .
#   docker run --rm -p 8002:8002 --env-file ../../.env voicebot-tts
# The image has the Hugging Face backends (hf_endpoint, hf_provider, hf_space), not
# TTS_BACKEND=local: torch and the weights would make it many GB for laptops without a GPU.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/uv

# api.py looks for .env two folders up, so the code keeps the repo layout: /app/src/tts.
WORKDIR /app/src/tts
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/src/tts/.venv/bin:$PATH"

# Dependencies in their own layer, so code changes don't reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra space --no-install-project

COPY *.py ./

RUN useradd --system --no-create-home tts
USER tts

EXPOSE 8002
HEALTHCHECK --interval=30s --timeout=3s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8002/health')"
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8002"]
