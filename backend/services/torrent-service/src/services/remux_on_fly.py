# src/services/remux_on_fly.py
import subprocess
from pathlib import Path
from typing import Generator

def mkv_to_fmp4_stream(video_path: Path) -> Generator[bytes, None, None]:
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel", "error",
        "-i", str(video_path),
        "-c:v", "copy",  
        "-c:a", "aac",
        "-movflags", "frag_keyframe+empty_moov+faststart",
        "-f", "mp4",
        "pipe:1"
    ]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    while True:
        chunk = proc.stdout.read(1024 ** 2)  # 1MB 
        if not chunk:
            break
        yield chunk

    proc.wait()
