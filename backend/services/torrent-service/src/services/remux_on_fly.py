import asyncio
import json
from pathlib import Path

from src.core.config import FFMPEG_THREADS

# One conversion at a time; subsequent viewers reuse the finished MP4.
conversion_slot = asyncio.Lock()
codec_cache: dict[Path, tuple[bool, bool]] = {}


async def media_codecs(video_path: Path) -> tuple[bool, bool]:
    if video_path in codec_cache:
        return codec_cache[video_path]
    proc = await asyncio.create_subprocess_exec(
        "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video_path),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        output, error = await asyncio.wait_for(proc.communicate(), 30)
        if proc.returncode:
            raise ValueError("Cannot read video metadata: " + error.decode(errors="replace")[-300:])
        streams = json.loads(output).get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video"), {})
        audio = [s for s in streams if s.get("codec_type") == "audio"]
        if not video:
            raise ValueError("No video track found")
        video_ok = video.get("codec_name") == "h264" and video.get("pix_fmt") in {"yuv420p", "yuvj420p"}
        audio_ok = not audio or (len(audio) == 1 and audio[0].get("codec_name") == "aac" and audio[0].get("channels", 99) <= 2)
        codec_cache[video_path] = (video_ok, audio_ok)
        return video_ok, audio_ok
    finally:
        if proc.returncode is None:
            proc.kill()
        await proc.wait()


async def prepare_browser_mp4(video_path: Path) -> Path:
    """Only call for a completed source: FFmpeg cannot safely read sparse holes."""
    output = video_path.with_name(video_path.name + ".browser.mp4")
    async with conversion_slot:
        if output.exists() and output.stat().st_size > 0 and output.stat().st_mtime >= video_path.stat().st_mtime:
            return output
        video_ok, audio_ok = await media_codecs(video_path)
        if video_path.suffix.lower() == ".mp4" and video_ok and audio_ok:
            return video_path
        temporary = output.with_suffix(".partial.mp4")
        cmd = ["ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
               "-threads", str(FFMPEG_THREADS), "-i", str(video_path),
               "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn"]
        if video_ok:
            cmd += ["-c:v", "copy"]
        else:
            cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-threads", str(FFMPEG_THREADS), "-filter_threads", "1",
                    "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p"]
        cmd += ["-c:a", "aac", "-ac", "2", "-movflags", "+faststart", str(temporary)]
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
        )
        try:
            # communicate drains stderr, preventing a full pipe from blocking FFmpeg.
            _, error = await asyncio.wait_for(proc.communicate(), 7200)
            if proc.returncode or not temporary.exists() or temporary.stat().st_size == 0:
                raise ValueError("Video conversion failed: " + error.decode(errors="replace")[-300:])
            temporary.replace(output)
            return output
        finally:
            if proc.returncode is None:
                proc.kill()
            await proc.wait()
            temporary.unlink(missing_ok=True)
