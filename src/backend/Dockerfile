# Voicebot API. Build and run from src/backend:
#   docker build -t voicebot-api .
#   docker run --rm -p 8000:8000 --env-file ../../.env voicebot-api
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    CSS_APP_IN_CONTAINER=1

# Dependencies in their own layer, so code changes don't reinstall them.
COPY pyproject.toml uv.lock ./
# The claude extra (Claude Agent SDK) makes CSS_APP_BACKEND=claude available;
# it needs ANTHROPIC_API_KEY, as the container cannot use a Claude Code login.
# Without the key, CSS_APP_IN_CONTAINER makes the API use apertus (with LLM_API_KEY) or dummy.
# ANONYMIZE=true adds the anonymize extra (GLiNER2 with PyTorch, several GB): the model
# of anonymize.py, switched on with PII_MODEL. docker-compose.yml passes it from .env.
ARG ANONYMIZE=false
RUN uv sync --frozen --no-dev --no-install-project --extra claude \
    $([ "$ANONYMIZE" = true ] && echo --extra anonymize)

COPY *.py ./
COPY kb ./kb
COPY mock ./mock

# A home folder, because Claude Code (behind CSS_APP_BACKEND=claude) keeps its settings there.
RUN useradd --system --create-home api
# Database and uploaded documents (db.py); compose mounts the api-storage volume here.
RUN mkdir /app/storage && chown api /app/storage
# Where INTERACTION_LOG_DIR=/data/interactions writes (docker-compose.yml mounts a volume
# here); owned by the user the API runs as, and a new volume takes that over.
RUN install -d -o api /data/interactions
# Hugging Face cache for the PII_MODEL download (docker-compose.yml mounts a volume here).
RUN install -d -o api /data/pii-models
ENV HF_HOME=/data/pii-models
USER api

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
# One process per container; scale by running more containers behind a load balancer.
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
