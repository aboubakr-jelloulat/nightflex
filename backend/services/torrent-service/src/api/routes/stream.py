import asyncio
import mimetypes
import re
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, Response as FastAPIResponse
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.db.database import get_db
from infrastructure.db.repository import get_by_tmdb_id
from src.api.routes.torrent import DOWNLOAD_PATH, TorrentPayload, get_job, save_job, start_torrent
from src.core.auth import CurrentUser, get_current_user
from src.services.remux_on_fly import mkv_to_fmp4_stream

router = APIRouter(prefix="/stream", tags=["stream"])

WAIT_TIMEOUT = 300
POLL_INTERVAL = 3
FILE_CHUNK_SIZE = 1024 * 1024
SUPPORTED_VIDEO_SUFFIXES = {".mp4", ".mkv"}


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


async def iter_file_range(path: Path, start: int, length: int) -> AsyncIterator[bytes]:
    """Read only the requested interval and keep blocking disk reads off the loop."""
    with path.open("rb") as file:
        file.seek(start)
        remaining = length
        while remaining > 0:
            chunk = await asyncio.to_thread(file.read, min(FILE_CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def media_type_for(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


async def serve_mp4(path: Path, request: Request, range_header: str | None):
    file_size = path.stat().st_size
    media_type = media_type_for(path)
    base_headers = {"Accept-Ranges": "bytes", "Cache-Control": "no-store"}

    if not range_header:
        if request.method == "HEAD":
            return FastAPIResponse(
                status_code=200,
                media_type=media_type,
                headers={**base_headers, "Content-Length": str(file_size)},
            )
        return FileResponse(path, media_type=media_type, headers=base_headers)

    start, end = parse_byte_range(range_header, file_size)
    content_length = end - start + 1
    headers = {
        **base_headers,
        "Content-Length": str(content_length),
        "Content-Range": f"bytes {start}-{end}/{file_size}",
    }
    if request.method == "HEAD":
        return FastAPIResponse(status_code=206, media_type=media_type, headers=headers)
    return StreamingResponse(
        iter_file_range(path, start, content_length),
        status_code=206,
        media_type=media_type,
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


@router.api_route("/watch/{job_id}", methods=["GET", "HEAD"])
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

    return await serve_mp4(video_path, request, range_header)
