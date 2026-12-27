FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    NBA_AGENT_ROOT=/app \
    NBA_AGENT_SKIP_LIVE_BOOTSTRAP=true \
    PORT=8080

WORKDIR /app

# Install package dependencies first for better layer caching
COPY pyproject.toml README.md ./
COPY src ./src
COPY web ./web

RUN pip install --no-cache-dir . \
    && mkdir -p /app/data/briefings \
    && python -c "from pathlib import Path; from nba_voice_agent.ingest.snapshot_builder import build_eval_snapshot; build_eval_snapshot(Path('/app/data/nba_live.duckdb'), Path('/app/data/nba_corpus.jsonl'))" \
    && useradd --create-home --uid 1000 appuser \
    && chown -R appuser:appuser /app/data

USER appuser

EXPOSE 8080

CMD ["sh", "-c", "exec uvicorn nba_voice_agent.server:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
