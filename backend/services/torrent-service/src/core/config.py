import os
from pathlib import Path

DOWNLOAD_PATH = Path(os.getenv("DOWNLOAD_PATH", "/tmp/nightflex/movies"))
DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)

STREAM_PROGRESS = 1
DOWNLOAD_TIMEOUT_SECONDS = 3600

MAX_ACTIVE_DOWNLOADS = max(1, int(os.getenv("MAX_ACTIVE_DOWNLOADS", "2")))
DOWNLOAD_STALL_SECONDS = 180
DOWNLOAD_RATE_LIMIT = 10 * 1024 * 1024
UPLOAD_RATE_LIMIT = 1024 * 1024
FFMPEG_THREADS = max(1, int(os.getenv("FFMPEG_THREADS", "2")))
