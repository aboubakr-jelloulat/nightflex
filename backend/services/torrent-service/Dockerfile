
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DOWNLOAD_PATH=/app/downloads

WORKDIR /app


COPY requirements.txt .
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 1001 nightflex \
    && useradd --system --uid 1001 --gid 1001 --create-home nightflex \
    && mkdir -p "$DOWNLOAD_PATH" \
    && chown nightflex:nightflex "$DOWNLOAD_PATH"

COPY --chown=nightflex:nightflex . .
COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/torrent-entrypoint


USER root

EXPOSE 8001

ENTRYPOINT ["/usr/local/bin/torrent-entrypoint"]
CMD ["python", "run.py"]
