# python:3.12-slim — digest bumped by Renovate in PRs
FROM python:3.12-slim@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de

LABEL maintainer="Bart"
LABEL version="1.0.0"
LABEL description="AI Service"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN useradd -u 10001 -m appuser
WORKDIR /app

COPY --chown=appuser:appuser requirements.lock .
RUN pip install --no-cache-dir --require-hashes -r requirements.lock

COPY --chown=appuser:appuser . .

USER appuser
EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${AI_SERVICE_PORT:-8000}"]
