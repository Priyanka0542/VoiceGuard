FROM node:22-alpine AS frontend-builder

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/index.html frontend/tsconfig.json frontend/tsconfig.node.json frontend/vite.config.ts ./
COPY frontend/src ./src
RUN npm run build

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    SEED_SAMPLE_DATA=true

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r /app/requirements.lock

COPY pyproject.toml /app/pyproject.toml
COPY src /app/src
COPY policies /app/policies
COPY data /app/data
COPY benchmarks /app/benchmarks
COPY --from=frontend-builder /frontend/dist /app/static

RUN useradd --create-home --shell /bin/bash voiceguard \
    && chown -R voiceguard:voiceguard /app
USER voiceguard

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=5 \
    CMD curl -fsS http://127.0.0.1:8000/ready || exit 1

CMD ["uvicorn", "voiceguard.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
