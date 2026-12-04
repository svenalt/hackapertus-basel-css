# Speech-to-text service. Usually started by docker compose at the repo root; alone, from src/stt:
#   docker build -t voicebot-stt .
#   docker run --rm -p 8001:8001 --env-file ../../.env -v whisper-models:/models voicebot-stt
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/uv

# api.py looks for .env two folders up, so the code keeps the repo layout: /app/src/stt.
WORKDIR /app/src/stt
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/src/stt/.venv/bin:$PATH" \
    HF_HOME=/models

# Dependencies in their own layer, so code changes don't reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY *.py ./

# Whisper models (STT_BACKEND=local) are downloaded on first use into /models;
# mount a volume there so they survive container restarts.
RUN useradd --system --no-create-home stt && mkdir -p /models && chown stt /models
USER stt

EXPOSE 8001
HEALTHCHECK --interval=30s --timeout=3s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8001/health')"
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8001"]
