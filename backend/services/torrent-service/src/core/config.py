import os
from pathlib import Path

DOWNLOAD_PATH = Path(os.getenv("DOWNLOAD_PATH", "/tmp/nightflex/movies"))
DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)

# One percent is not a safe playback buffer for a multi-gigabyte torrent.
# Keep it configurable, but require a meaningful sequential buffer by default.
STREAM_PROGRESS = float(os.getenv("STREAM_PROGRESS", "5.0"))
DOWNLOAD_TIMEOUT_SECONDS = 3600
