import subprocess
from pathlib import Path
from typing import Generator

def to_fmp4_stream(video_path: Path) -> Generator[bytes, None, None]:
    """Produce a browser-safe progressive stream from an incomplete torrent.

    A torrent being *streamable* only says its first pieces exist. It does not
    say its source codec is supported by the browser. Copying an HEVC/MKV video
    track into an MP4 therefore still leaves Chrome unable to play it. H.264 +
    AAC fragmented MP4 is deliberately used for the partial-download path.
    """
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel", "error",
        "-i", str(video_path),
        "-map", "0:v:0",
        "-map", "0:a:0?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-tune", "zerolatency",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-movflags", "frag_keyframe+empty_moov+default_base_moof",
        "-f", "mp4",
        "pipe:1"
    ]

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    try:
        while True:
            # Do not wait for a full megabyte before yielding the fMP4 header;
            # that made the native player look hung while ffmpeg was working.
            chunk = proc.stdout.read(64 * 1024)
            if not chunk:
                break
            yield chunk
    finally:
        # A browser navigating away closes the HTTP response before ffmpeg has
        # remuxed the entire file. Always reap it so abandoned playback cannot
        # keep consuming CPU or file descriptors in the torrent container.
        if proc.stdout:
            proc.stdout.close()
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
