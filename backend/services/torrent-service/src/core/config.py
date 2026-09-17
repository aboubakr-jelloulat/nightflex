import os
from pathlib import Path

DOWNLOAD_PATH = Path(os.getenv("DOWNLOAD_PATH", "/tmp/nightflex/movies"))
DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)

# Start checking early. Actual playback readiness is verified by FFmpeg, so
# this is only a probe threshold—not a percentage-based stream guarantee.
STREAM_PROGRESS = float(os.getenv("STREAM_PROGRESS", "1.0"))
DOWNLOAD_TIMEOUT_SECONDS = 3600
