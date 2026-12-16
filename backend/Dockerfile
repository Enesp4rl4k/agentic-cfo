# ── Stage 1: build deps in a venv ─────────────────────────────────────────────
FROM python:3.12-slim AS builder

# System libs needed to compile native extensions (psycopg2, etc.)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Create an isolated virtualenv so we can copy it cleanly to the runner stage
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt -c constraints.txt

# The token-counting vocabulary (tiktoken, encoding pinned to ENCODING_NAME in app/services/token_count.py) is fetched
# HERE, once, and travels in the image: the running container never downloads it (restricted egress, AI off). The
# download is hash-checked by tiktoken itself, and a failed fetch fails the build. A builder with no route to
# openaipublic.blob.core.windows.net can pass `--build-arg FETCH_TIKTOKEN_VOCAB=false`: the image then counts tokens
# by the 4-characters estimate and logs one warning when the AI is on.
ARG FETCH_TIKTOKEN_VOCAB=true
ENV TIKTOKEN_CACHE_DIR=/opt/tiktoken
RUN mkdir -p "$TIKTOKEN_CACHE_DIR" && \
    if [ "$FETCH_TIKTOKEN_VOCAB" = "true" ]; then \
        python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"; \
    fi

# ── Stage 2: runtime image ─────────────────────────────────────────────────────
FROM python:3.12-slim AS runner

# Runtime system deps only (no build tools)
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-tur \
    tesseract-ocr-eng \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Non-root user for security
RUN groupadd --system --gid 1001 appgroup && \
    useradd --system --uid 1001 --gid appgroup appuser

WORKDIR /app

# Copy the pre-built virtualenv from builder
COPY --from=builder /opt/venv /opt/venv
# World-readable, written by nobody at runtime (see the builder stage); tiktoken reads it from here.
COPY --from=builder /opt/tiktoken /opt/tiktoken
ENV PATH="/opt/venv/bin:$PATH" TIKTOKEN_CACHE_DIR=/opt/tiktoken

# Only what the API and workers run: the code and the migrations. A recursive
# copy of the build context took whatever lay beside it — a developer's SQLite
# files hold real tenants' data and encrypted connector secrets.
COPY --chown=appuser:appgroup app ./app
COPY --chown=appuser:appgroup alembic ./alembic
COPY --chown=appuser:appgroup alembic.ini ./

# The two host-side operator commands the runbooks run INSIDE the container
# (`dc exec backend python scripts/issue_pilot_invite.py`, `scripts/reapply_erasures.py`
# after a restore). The demo/seed scripts beside them stay out of the image.
# Root-owned and read-only for the app user: it can run them, not change them.
COPY scripts/issue_pilot_invite.py scripts/reapply_erasures.py ./scripts/

# Directories the app writes at runtime (uploads; boardroom memory under data/)
RUN mkdir -p /app/uploads /app/data && chown appuser:appgroup /app/uploads /app/data

# Which build is this? Shown on /api/v1/version and used as the Sentry release.
#   docker build --build-arg GIT_SHA=$(git rev-parse --short HEAD) --build-arg BUILD_TIME=$(date -u +%FT%TZ) ...
ARG GIT_SHA=
ARG BUILD_TIME=
ENV GIT_SHA=$GIT_SHA BUILD_TIME=$BUILD_TIME

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "2", "--log-level", "info"]
