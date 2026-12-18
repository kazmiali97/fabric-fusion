# Multi-stage slim build — packages installed into system Python
# so the .:/app dev volume mount can't shadow them
FROM python:3.11-slim AS builder

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_SYSTEM_PYTHON=1 \
    UV_NO_CACHE=1

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

# Install all dependencies into system Python from lockfile (cached layer)
COPY pyproject.toml uv.lock* ./
RUN uv export --frozen --no-dev --no-hashes -o /tmp/requirements.txt && \
    uv pip install --system --no-cache -r /tmp/requirements.txt

# Copy source and install the project editable (no-deps — already installed above)
COPY . .
RUN uv pip install --system --no-cache -e . --no-deps

# Runtime stage
FROM python:3.11-slim AS runtime-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app:/app/src

WORKDIR /app

# Copy packages from builder's system Python — unaffected by any /app volume mount
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY --from=builder /app/run_web_app.py /app/generate_image.py ./
COPY --from=builder /app/src ./src/
COPY --from=builder /app/totodev ./totodev/

RUN mkdir -p volatile/uploads volatile/results src/users

EXPOSE 35469

ENV FLASK_ENV=production \
    FLASK_DEBUG=False \
    FLASK_HOST=0.0.0.0 \
    FLASK_PORT=35469

# Use Python's built-in urllib — no curl needed
HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:35469/')" || exit 1

CMD ["sh", "-c", "python3 src/email_bot/email_bot.py & python3 run_web_app.py"]
