FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    python3-dev \
    libboost-all-dev \
    gosu \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

RUN addgroup --system --gid 1001 nightflex && \
    adduser --system --uid 1001 --gid 1001 nightflex && \
    chown -R nightflex:nightflex /app

EXPOSE 8001

CMD sh -c '\
    mkdir -p "${DOWNLOAD_PATH:-/tmp/nightflex/movies}" && \
    chown -R nightflex:nightflex "${DOWNLOAD_PATH:-/tmp/nightflex/movies}" && \
    exec gosu nightflex uvicorn \
        src.main:app \
        --host 0.0.0.0 \
        --port 8001 \
        --reload \
    '