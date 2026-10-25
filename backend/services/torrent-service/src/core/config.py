import os
from pathlib import Path

DOWNLOAD_PATH = Path(os.getenv("DOWNLOAD_PATH", "/tmp/nightflex/movies"))
DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)

STREAM_PROGRESS = 1

FFMPEG_THREADS = max(1, int(os.getenv("FFMPEG_THREADS", "2")))
