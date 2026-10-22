import asyncio
from collections.abc import AsyncIterator
from pathlib import Path


async def mkv_to_fmp4_stream(video_path: Path) -> AsyncIterator[bytes]:
    """Stream an MKV or MP4 as fragmented MP4 without blocking the event loop."""
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel", "error",
        *(["-re"] if video_path.suffix.lower() == ".mp4" else []),
        "-i", str(video_path),
        "-c:v", "copy",
        "-c:a", "aac",
        *(["-ac", "2"] if video_path.suffix.lower() == ".mp4" else []),
        "-movflags", "frag_keyframe+empty_moov+faststart",
        "-f", "mp4",
        "pipe:1",
    ]

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    try:
        while True:
            chunk = await proc.stdout.read(1024 ** 2)
            if not chunk:
                break
            yield chunk
    finally:
        # Kill ffmpeg if the client disconnected mid-stream
        if proc.returncode is None:
            proc.kill()
        await proc.wait()
