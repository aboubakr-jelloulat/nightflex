
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential python3-dev libboost-all-dev \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
RUN pip install -r requirements.txt


FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    DOWNLOAD_PATH=/app/downloads \
    HOME=/home/nightflex

# ffmpeg converts downloaded videos to a streamable format
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system --gid 1001 nightflex \
    && useradd --system --uid 1001 --gid 1001 --create-home nightflex \
    && mkdir -p "$DOWNLOAD_PATH" \
    && chown nightflex:nightflex "$DOWNLOAD_PATH"

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv

COPY --chown=nightflex:nightflex . .
COPY --chmod=755 docker-entrypoint.sh /usr/local/bin/torrent-entrypoint

# The bind-mounted download directory is owned by the host, so its ownership
# cannot be set at image-build time. The entrypoint repairs that one directory
# and then drops privileges before the service starts.
USER root

EXPOSE 8001

ENTRYPOINT ["/usr/local/bin/torrent-entrypoint"]
CMD ["python", "run.py"]
