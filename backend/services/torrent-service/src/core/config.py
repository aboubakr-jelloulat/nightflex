import os
from pathlib import Path

DOWNLOAD_PATH = Path(os.getenv("DOWNLOAD_PATH", "/tmp/nightflex/movies"))
DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)

STREAM_PROGRESS = 1
JOB_LIMITS = 2
