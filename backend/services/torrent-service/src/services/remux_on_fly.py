import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

_remux_slots = asyncio.Semaphore(10)
_transcode_slots = asyncio.Semaphore(5)
_probe_slots = asyncio.Semaphore(10)
FFPROBE_TIMEOUT_SECONDS = 5


async def _video_codec(video_path: Path) -> str:
    async with _probe_slots:
        probe = await asyncio.create_subprocess_exec(
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=codec_name",
            "-of", "default=noprint_wrappers=1:nokey=1", str(video_path),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            output, _ = await asyncio.wait_for(
                probe.communicate(), timeout=FFPROBE_TIMEOUT_SECONDS)
        except (TimeoutError, asyncio.CancelledError):
            if probe.returncode is None:
                probe.kill()
            await probe.wait()
            raise
    return output.decode().strip()


async def mkv_to_fmp4_stream(video_path: Path) -> AsyncIterator[bytes]:
    """Stream an MKV or MP4 as fragmented MP4 without blocking the event loop."""
    transcode = await _video_codec(video_path) != "h264"
    video_args = ["-c:v", "copy"]
    slots = _remux_slots
    if transcode:
        video_args = ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-threads", "1"]

        slots = _transcode_slots

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel", "error",
        "-i", str(video_path),
        *video_args,
        "-c:a", "aac",
        "-movflags", "frag_keyframe+empty_moov+faststart",
        "-f", "mp4",
        "pipe:1",
    ]

    async with slots:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE, # PIPE : create a pip to communicate with the child process allowing us to read its output.
            stderr=asyncio.subprocess.DEVNULL,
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

    # ffmpeg : the executable command to run ffmpeg
    # -y : automatically answers "yes" when asked to overwrite files
    # -hide_banner : hides the banner that ffmpeg prints at the start of its output
    # -loglevel error : only show error messages
    # -i : specifies the input file
    # -c:v video codec copy : copies the video stream without reencoding
        # this process is called remuxing: changing the container without re-encoding the video.

    # -c:a aac : audio codec : re-encodes the audio stream to AAC format, because some players may not support the original audio format.
    # -movflags frag_keyframe+empty_moov+faststart : sets flags for the output MP4 file to make it streamable:
        # frag_keyframe : creates a fragmented MP4 file, which allows playback to start before the entire file is downloaded.
        # empty_moov : creates an empty 'moov' atom at the start of the file, which contains metadata about the file and allows playback to start before the entire file is downloaded.
        # faststart : moves the 'moov' atom to the start of the file, which allows playback to start before the entire file is downloaded.
    # -f mp4 : specifies the output format as MP4
    # pipe:1 : normally, FFmpeg writes to a file,(pipe:1) sends the output bytes to Python instead of saving them to a destination file.
