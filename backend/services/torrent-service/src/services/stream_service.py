import asyncio
import logging
import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import BackgroundTasks, HTTPException, Request, Response as FastAPIResponse
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.routes.torrent import DOWNLOAD_PATH, TorrentPayload, get_job, start_torrent
from src.core.job_store import get_handle
from src.services.remux_on_fly import media_codecs, prepare_browser_mp4
from src.services.torrent_service import mark_touched

WAIT_TIMEOUT = 300
POLL_INTERVAL = 3
FILE_CHUNK_SIZE = 1024 * 1024
SUPPORTED_VIDEO_SUFFIXES = {".mp4", ".mkv"}
MOOV_START_BYTES = 10 * 1024 * 1024
MOOV_END_BYTES = 15 * 1024 * 1024
READ_AHEAD_PIECES = 5
PIECE_WAIT_INTERVAL = 0.5
logger = logging.getLogger(__name__)



def find_video_file(job: dict) -> Path | None:
    path = Path(job.get("video_path") or job.get("download_path") or DOWNLOAD_PATH)
    try:
        if path.is_file():
            return path if path.suffix.lower() in SUPPORTED_VIDEO_SUFFIXES else None
        if not path.is_dir():
            return None
        files = [
            file for file in path.rglob("*")
            if file.is_file() and file.suffix.lower() in SUPPORTED_VIDEO_SUFFIXES
            and not file.name.endswith((".browser.mp4", ".partial.mp4"))
        ]
        return max(files, key=lambda file: file.stat().st_size, default=None)
    except OSError:
        return None


def find_english_subtitle(job: dict) -> Path | None:
    video = find_video_file(job)
    if not video:
        return None
    for file in video.parent.rglob("*"):
        name = file.name.lower()
        if file.is_file() and file.suffix.lower() in {".srt", ".vtt"} and ("english" in name or ".en." in name or "_en." in name):
            return file
    return None


async def wait_for_streamable_job(job_id: str, complete: bool = False) -> dict:
    """Wait without blocking the event loop until the existing job is playable."""
    deadline = asyncio.get_running_loop().time() + WAIT_TIMEOUT
    while True:
        job = get_job(job_id)
        if not job:
            raise HTTPException(404, "Job not found")
        if job.get("status") == "failed":
            raise HTTPException(500, f"Download failed: {job.get('error', 'unknown error')}")
        if job.get("status") == "complete" or (not complete and job.get("streamable", False)):
            return job

        remaining = deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise HTTPException(408, "Timed out waiting for stream to become ready")
        await asyncio.sleep(min(POLL_INTERVAL, remaining))


def range_not_satisfiable(file_size: int) -> HTTPException:
    return HTTPException(
        status_code=416,
        detail="Requested range is not satisfiable",
        headers={"Content-Range": f"bytes */{file_size}"},
    )


def parse_byte_range(range_header: str, file_size: int) -> tuple[int, int]:
    """Parse an HTTP Range header and return the start and end byte positions"""
    value = range_header.strip()
    if file_size <= 0 or not value.startswith("bytes=") or "," in value:
        raise range_not_satisfiable(file_size)

    match = re.fullmatch(r"(\d*)-(\d*)", value.removeprefix("bytes="))
    if not match:
        raise range_not_satisfiable(file_size)

    start_text, end_text = match.groups()
    if not start_text and not end_text:
        raise range_not_satisfiable(file_size)

    try:
        if start_text:
            start = int(start_text)
            end = min(int(end_text), file_size - 1) if end_text else file_size - 1
            if start > end or start >= file_size:
                raise range_not_satisfiable(file_size)
            return start, end

        suffix_length = int(end_text)
    except ValueError:
        raise range_not_satisfiable(file_size) from None

    if suffix_length <= 0:
        raise range_not_satisfiable(file_size)
    return max(file_size - suffix_length, 0), file_size - 1


def get_piece_for_byte_offset(byte_offset: int, piece_length: int) -> int:
    """Given a byte position in the torrent, tell me which piece number contains it."""
    if byte_offset < 0 or piece_length <= 0:
        raise ValueError("byte offset and piece length must be valid")
    return byte_offset // piece_length


def check_moov_position(file_path: Path) -> str:
    """Look at the first 10 MB and the last 15 MB of an MP4 file and report whether the moov atom is at the "start", at the "end", or not_found """
    try:
        file_size = file_path.stat().st_size
        if file_size <= 0:
            return "not_found"
        with file_path.open("rb") as file:
            if b"moov" in file.read(min(MOOV_START_BYTES, file_size)):
                return "start"
            if file_size > MOOV_START_BYTES:
                file.seek(max(file_size - MOOV_END_BYTES, 0))
                if b"moov" in file.read(MOOV_END_BYTES):
                    return "end"
    except OSError:
        return "not_found"
    return "not_found"


def _torrent_file_metadata(handle: Any, video_path: Path, job: dict) -> tuple[int, int, int, int] | None:
    """ask libtorrent for the torrent manifest, returns file_size, file_offset, piece_length, piece_count."""
    try:
        info = handle.torrent_file()
        files = info.files()
        piece_length = int(info.piece_length())
        piece_count = int(info.num_pieces())
        if piece_length <= 0 or piece_count <= 0:
            return None

        root = Path(job.get("download_path") or DOWNLOAD_PATH)
        try:
            relative_path = video_path.relative_to(root).as_posix()
        except ValueError:
            logger.warning("Video path %s is not relative to root %s", video_path, root)
            return None

        for index in range(files.num_files()):
            torrent_path = Path(files.file_path(index)).as_posix()
            if torrent_path == relative_path:
                return (int(files.file_size(index)),
                    int(files.file_offset(index)), piece_length, piece_count)
            
    except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
        logger.exception("Could not read torrent metadata for %s", video_path)
    return None


def _prioritize_pieces(handle: Any, pieces: range) -> list[int]:
    """drop whatever else you are doing and fetch this. = download these pieces NOW, at maximum priority."""
    requested: list[int] = []
    for piece in pieces:
        try:
            handle.set_piece_deadline(piece, 0)
            handle.piece_priority(piece, 7)
            requested.append(piece)
        except (AttributeError, RuntimeError, TypeError, ValueError):
            logger.warning("Could not prioritize torrent piece %s", piece, exc_info=True)
    return requested


def _prioritize_file_tails(handle: Any, file_offset: int, file_size: int, piece_length: int, piece_count: int) -> None:
    """download the first 10 MB and the last 15 MB of the video file first, because that's where the MP4 moov atom lives"""
    if file_size <= 0:
        return

    ranges = (
        (file_offset, file_offset + min(MOOV_START_BYTES, file_size) - 1),
        (file_offset + max(file_size - MOOV_END_BYTES, 0), file_offset + file_size - 1))
    
    for start, end in ranges:
        first = max(get_piece_for_byte_offset(start, piece_length), 0)
        last = min(get_piece_for_byte_offset(end, piece_length), piece_count - 1)
        if first <= last:
            _prioritize_pieces(handle, range(first, last + 1))


def _piece_available(handle: Any, piece: int) -> bool:
    try:
        return bool(handle.have_piece(piece))
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return False


async def _wait_for_piece(handle: Any, piece: int, last_piece: int, request_start: int, request_end: int) -> None:
    """Keep the HTTP request open and wait until a specific torrent piece is downloaded instead of returning an error."""
    requested = _prioritize_pieces(handle, range(piece, min(piece + READ_AHEAD_PIECES + 1, last_piece + 1)))
    missing = [candidate for candidate in requested if not _piece_available(handle, candidate)]
    if missing:
        logger.info(
            "User requested bytes %s-%s, missing pieces %s; setting deadline and waiting...",
            request_start, request_end, missing)

    waited = 0.0
    while not _piece_available(handle, piece):
        await asyncio.sleep(PIECE_WAIT_INTERVAL)
        waited += PIECE_WAIT_INTERVAL
        if _piece_available(handle, piece):
            return
        if not handle.is_valid() or handle.status().paused:
            raise HTTPException(503, "The download stopped before the requested piece arrived")
        if waited >= 60:
            raise HTTPException(504, "Timed out waiting for video data. Try again or choose another source.")



async def _wait_for_physical_bytes(path: Path, required_end: int) -> None:
    """wait until the OS has actually written bytes to disk"""
    deadline = asyncio.get_running_loop().time() + 60
    while True:
        if asyncio.get_running_loop().time() >= deadline:
            raise HTTPException(504, "Timed out waiting for video data on disk")
        try:
            if path.stat().st_size >= required_end:
                return
        except OSError:
            pass
        await asyncio.sleep(0.2)


async def iter_growing_file_range(path: Path, start: int, end: int, handle: Any | None,
    file_offset: int, piece_length: int | None, last_piece: int | None) -> AsyncIterator[bytes]:
    """Yield a range from a growing torrent file, waiting at every missing piece."""
    position = start
    with path.open("rb") as file:
        while position <= end:
            piece_end = end
            if handle is not None and piece_length and last_piece is not None:
                piece = get_piece_for_byte_offset(file_offset + position, piece_length)
                await _wait_for_piece(handle, piece, last_piece, start, end)
                piece_end = min(end, ((piece + 1) * piece_length) - file_offset - 1)

            required_end = piece_end + 1
            await _wait_for_physical_bytes(path, required_end)
            file.seek(position)
            bytes_in_piece = piece_end - position + 1
            while bytes_in_piece > 0:
                chunk = await asyncio.to_thread(file.read, min(FILE_CHUNK_SIZE, bytes_in_piece))
                if not chunk:
                    raise IOError("Video file ended before the requested range")
                position += len(chunk)
                bytes_in_piece -= len(chunk)
                yield chunk



async def serve_growing_mp4(job_id: str, job: dict, path: Path, request: Request, range_header: str | None):
    """This is the MP4 playback engine. It serves a video file that is still being downloaded, using HTTP byte ranges,
        and pauses the response (instead of failing) when the browser asks for bytes that haven't arrived yet."""
    

    handle = get_handle(job_id)
    metadata = _torrent_file_metadata(handle, path, job) if handle is not None else None
    if metadata:
        total_size, file_offset, piece_length, piece_count = metadata
        _prioritize_file_tails(handle, file_offset, total_size, piece_length, piece_count)
    else:
        if job.get("status") != "complete":
            raise HTTPException(503, "Active torrent metadata is unavailable; retry the stream")
        try:
            total_size = path.stat().st_size
        except OSError:
            raise HTTPException(404, "Video file not found") from None
        file_offset = 0
        piece_length = None
        piece_count = None

    if total_size <= 0:
        raise HTTPException(503, "Video file is still being prepared")

    if range_header:
        start, end = parse_byte_range(range_header, total_size)
    else:
        start, end = 0, total_size - 1

    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "no-store",
        "Content-Length": str(end - start + 1),
    }
    status_code = 206 if range_header else 200
    if range_header:
        headers["Content-Range"] = f"bytes {start}-{end}/{total_size}"
    if request.method == "HEAD":
        return FastAPIResponse(status_code=status_code, media_type="video/mp4", headers=headers)

    if handle is not None and piece_length and piece_count:
        first_piece = get_piece_for_byte_offset(file_offset + start, piece_length)
        last_piece = min(get_piece_for_byte_offset(file_offset + end, piece_length), piece_count - 1)
        await _wait_for_piece(handle, first_piece, last_piece, start, end)
        moov_position = check_moov_position(path)
        logger.info("Serving %s as a growing MP4 (moov atom: %s)", path.name, moov_position)
    else:
        last_piece = None

    return StreamingResponse(
        iter_growing_file_range(path, start, end, handle, file_offset, piece_length, last_piece),
        status_code=status_code,
        media_type="video/mp4",
        headers=headers,
    )


async def start_stream(payload: TorrentPayload, background_tasks: BackgroundTasks,
    db: AsyncSession):

    job = await start_torrent(payload=payload, background_tasks=background_tasks, db=db)
    return {"job_id": job["job_id"], "status": job["status"]}



async def english_subtitle(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    subtitle = find_english_subtitle(job)
    if not subtitle:
        raise HTTPException(404, "English subtitle not found")

    try:
        content = subtitle.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        raise HTTPException(404, "English subtitle not found") from None
    if subtitle.suffix.lower() == ".srt":
        content = "WEBVTT\n\n" + re.sub(r"(\d{2}:\d{2}:\d{2}),(\d{3})", r"\1.\2", content)
    elif not content.lstrip().startswith("WEBVTT"):
        content = "WEBVTT\n\n" + content
    return Response(content, media_type="text/vtt; charset=utf-8")


async def watch_stream(job_id: str, request: Request,
    range_header: str | None):

    job = await wait_for_streamable_job(job_id)

    video_path = find_video_file(job)
    if not video_path or not video_path.exists():
        raise HTTPException(404, "Video file not found")

    tmdb_id = job.get("payload", {}).get("tmdb_id")
    if tmdb_id:
        await mark_touched(int(tmdb_id))

    if video_path.suffix.lower() == ".mp4":
        handle = get_handle(job_id)
        metadata = _torrent_file_metadata(handle, video_path, job) if handle is not None else None
        if metadata and job["status"] != "complete":
            size, offset, length, count = metadata
            _prioritize_file_tails(handle, offset, size, length, count)
            # Probe only after the MP4 headers/tail have actually arrived.
            for first, last in ((0, min(size, MOOV_START_BYTES)), (max(0, size - MOOV_END_BYTES), size)):
                for piece in range((offset + first) // length, (offset + last - 1) // length + 1):
                    await _wait_for_piece(handle, piece, count - 1, first, last)
        elif job["status"] != "complete":
            raise HTTPException(503, "Active torrent metadata is unavailable; retry the stream")
        try:
            if all(await media_codecs(video_path)):
                return await serve_growing_mp4(job_id, job, video_path, request, range_header)
        except (ValueError, TimeoutError):
            pass  # Unusual MP4 layouts may need the completed file to be probed.

    # MKV and incompatible MP4 codecs need a complete source and one cached conversion.
    job = await wait_for_streamable_job(job_id, complete=True)
    try:
        video_path = await prepare_browser_mp4(video_path)
    except (ValueError, TimeoutError) as exc:
        raise HTTPException(422, "This source could not be prepared for playback") from exc
    return await serve_growing_mp4(job_id, job, video_path, request, range_header)
