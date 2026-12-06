# DevFlow AI backend (FastAPI). Git is required: DevFlow reads repositories with git.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 10001 devflow

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY evaluation ./evaluation

# Downloaded repositories and results. On free hosting this folder is temporary.
ENV DATA_DIR=/data \
    PYTHONUNBUFFERED=1
RUN mkdir -p /data && chown devflow:devflow /data
USER devflow

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
