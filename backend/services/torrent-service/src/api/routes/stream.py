import asyncio
import logging
import re
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, Response as FastAPIResponse
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.db.database import get_db
from infrastructure.db.repository import get_by_tmdb_id
from src.api.routes.torrent import DOWNLOAD_PATH, TorrentPayload, get_job, save_job, start_torrent
from src.core.auth import CurrentUser, get_current_user
from src.core.job_store import get_handle
from src.services.remux_on_fly import mkv_to_fmp4_stream

router = APIRouter(prefix="/stream", tags=["stream"])

WAIT_TIMEOUT = 300 # 5 minutes
POLL_INTERVAL = 3 # 3 seconds
FILE_CHUNK_SIZE = 1024 * 1024
SUPPORTED_VIDEO_SUFFIXES = {".mp4", ".mkv"}
MOOV_START_BYTES = 10 * 1024 * 1024
MOOV_END_BYTES = 15 * 1024 * 1024
READ_AHEAD_PIECES = 5
PIECE_WAIT_INTERVAL = 0.5
logger = logging.getLogger(__name__)


def find_video_file(job: dict) -> Path | None:
    path = Path(job.get("download_path") or DOWNLOAD_PATH)
    try:
        if path.is_file():
            return path if path.suffix.lower() in SUPPORTED_VIDEO_SUFFIXES else None
        if not path.is_dir():
            return None
        files = [
            file for file in path.rglob("*")
            if file.is_file() and file.suffix.lower() in SUPPORTED_VIDEO_SUFFIXES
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


async def wait_for_streamable_job(job_id: str) -> dict:
    """Wait without blocking the event loop until the existing job is playable."""
    deadline = asyncio.get_running_loop().time() + WAIT_TIMEOUT
    while True:
        job = get_job(job_id)
        if not job:
            raise HTTPException(404, "Job not found")
        if job.get("status") == "failed":
            raise HTTPException(500, f"Download failed: {job.get('error', 'unknown error')}")
        if job.get("streamable", False):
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
    """Parse one RFC 9110 byte range and return inclusive start/end offsets."""
    value = range_header.strip()
    if len(value) > 128 or not value.startswith("bytes=") or "," in value:
        raise range_not_satisfiable(file_size)

    match = re.fullmatch(r"(\d*)-(\d*)", value.removeprefix("bytes="))
    if not match or file_size <= 0:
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
    """Map a torrent-relative byte offset to its libtorrent piece index."""
    if byte_offset < 0 or piece_length <= 0:
        raise ValueError("byte offset and piece length must be valid")
    return byte_offset // piece_length


def check_moov_position(file_path: Path) -> str:
    """Locate an MP4 moov atom in the portions useful for progressive playback."""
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
    """Return final file size, torrent file offset, piece length and piece count."""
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
            relative_path = video_path.name

        fallback_index: int | None = None
        for index in range(files.num_files()):
            torrent_path = Path(files.file_path(index)).as_posix()
            if torrent_path == relative_path:
                return (
                    int(files.file_size(index)),
                    int(files.file_offset(index)),
                    piece_length,
                    piece_count,
                )
            if torrent_path == video_path.name or torrent_path.endswith(f"/{video_path.name}"):
                fallback_index = index

        if fallback_index is not None:
            return (
                int(files.file_size(fallback_index)),
                int(files.file_offset(fallback_index)),
                piece_length,
                piece_count,
            )
    except (AttributeError, OSError, RuntimeError, TypeError, ValueError):
        logger.exception("Could not read torrent metadata for %s", video_path)
    return None


def _prioritize_pieces(handle: Any, pieces: range) -> list[int]:
    """Urgently request pieces, retaining the last successful requests for logging."""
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
    """Keep the MP4 header and tail hot so metadata is available as early as possible."""
    if file_size <= 0:
        return

    ranges = (
        (file_offset, file_offset + min(MOOV_START_BYTES, file_size) - 1),
        (file_offset + max(file_size - MOOV_END_BYTES, 0), file_offset + file_size - 1),
    )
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


async def _wait_for_piece(
    handle: Any,
    piece: int,
    last_piece: int,
    request_start: int,
    request_end: int,
) -> None:
    """Wait for one missing piece without ending the HTTP response prematurely."""
    requested = _prioritize_pieces(handle, range(piece, min(piece + READ_AHEAD_PIECES + 1, last_piece + 1)))
    missing = [candidate for candidate in requested if not _piece_available(handle, candidate)]
    if missing:
        logger.info(
            "User requested bytes %s-%s, missing pieces %s; setting deadline and waiting...",
            request_start,
            request_end,
            missing,
        )

    waited = 0.0
    while not _piece_available(handle, piece):
        await asyncio.sleep(PIECE_WAIT_INTERVAL)
        waited += PIECE_WAIT_INTERVAL
        if waited >= 60:
            logger.warning(
                "Still waiting for torrent piece %s for requested bytes %s-%s; keeping response open",
                piece,
                request_start,
                request_end,
            )
            _prioritize_pieces(handle, range(piece, min(piece + READ_AHEAD_PIECES + 1, last_piece + 1)))
            waited = 0.0


async def _wait_for_physical_bytes(path: Path, required_end: int) -> None:
    """Do not treat a temporarily short, growing file as end-of-stream."""
    while True:
        try:
            if path.stat().st_size >= required_end:
                return
        except OSError:
            pass
        await asyncio.sleep(0.2)


async def iter_growing_file_range(
    path: Path,
    start: int,
    end: int,
    handle: Any | None,
    file_offset: int,
    piece_length: int | None,
    last_piece: int | None,
) -> AsyncIterator[bytes]:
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
                    await asyncio.sleep(0.2)
                    file.seek(position)
                    continue
                position += len(chunk)
                bytes_in_piece -= len(chunk)
                yield chunk


async def serve_growing_mp4(
    job_id: str,
    job: dict,
    path: Path,
    request: Request,
    range_header: str | None,
):
    """Serve a growing MP4 using real HTTP ranges and libtorrent piece scheduling."""
    handle = get_handle(job_id)
    metadata = _torrent_file_metadata(handle, path, job) if handle is not None else None
    if metadata:
        total_size, file_offset, piece_length, piece_count = metadata
        _prioritize_file_tails(handle, file_offset, total_size, piece_length, piece_count)
    else:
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
        "Content-Range": f"bytes {start}-{end}/{total_size}",
    }
    if request.method == "HEAD":
        return FastAPIResponse(status_code=206, media_type="video/mp4", headers=headers)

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
        status_code=206,
        media_type="video/mp4",
        headers=headers,
    )


@router.post("/start")
async def start_stream(
    payload: TorrentPayload,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
):
    existing = await get_by_tmdb_id(db, int(payload.tmdb_id))

    if existing and existing.status in ("complete", "streamable"):
        job_id = str(uuid.uuid4())
        save_job(job_id, {"job_id": job_id, "status": "ready", "streamable": True, "download_path": existing.file_path})
        return {"job_id": job_id, "status": "ready"}

    job = await start_torrent(payload=payload, background_tasks=background_tasks, db=db)
    return {"job_id": job["job_id"], "status": "downloading"}


@router.get("/subtitles/{job_id}/english")
async def english_subtitle(job_id: str, _: CurrentUser = Depends(get_current_user)):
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


@router.api_route("/watch/{job_id}", methods=["GET", "HEAD"], include_in_schema=False)
async def watch_stream(
    job_id: str,
    request: Request,
    range_header: str | None = Header(default=None, alias="Range"),
    _: CurrentUser = Depends(get_current_user),
):
    job = await wait_for_streamable_job(job_id)

    video_path = find_video_file(job)
    if not video_path or not video_path.exists():
        raise HTTPException(404, "Video file not found")

    if video_path.suffix.lower() == ".mkv":
        if request.method == "HEAD":
            return FastAPIResponse(
                status_code=200,
                media_type="video/mp4",
                headers={"Accept-Ranges": "none", "Cache-Control": "no-store"},
            )
        return StreamingResponse(
            mkv_to_fmp4_stream(video_path),
            media_type="video/mp4",
            headers={"Accept-Ranges": "none", "Cache-Control": "no-store"},
        )

    return await serve_growing_mp4(job_id, job, video_path, request, range_header)


# Keep the existing /watch URL for the native-player authentication worker,
# and expose the concise stream endpoint for API consumers.
router.add_api_route("/{job_id}", watch_stream, methods=["GET", "HEAD"], name="stream_media")
