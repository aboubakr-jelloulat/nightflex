import asyncio
import os
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.db.database import get_db
from infrastructure.db.repository import get_by_tmdb_id
from src.api.routes.torrent import (
    DOWNLOAD_PATH,
    TorrentPayload,
    start_torrent,
    get_job,
    get_handle,
)

router = APIRouter(prefix="/stream", tags=["stream"])

CHUNK = 1024 * 1024  # 1MB read chunks once a piece is available


def _find_largest_file(root: Path) -> Optional[Path]:
    """Torrents often contain one big video file plus small extras (nfo,
    sample, subs). Pick the largest file under the save path as 'the movie'."""
    candidates = [p for p in root.rglob("*") if p.is_file()]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_size)


def _wait_for_byte_range(handle, piece_length: int, start: int, end: int, timeout: float = 60.0) -> bool:
    """Bump priority/deadline on the pieces covering [start, end] and block
    (in a worker thread — see run_in_threadpool below) until they're on disk
    or we time out. Returns True if the range became available."""
    first_piece = start // piece_length
    last_piece = end // piece_length

    for idx in range(first_piece, last_piece + 1):
        handle.piece_priority(idx, 7)          # 7 = max priority
        handle.set_piece_deadline(idx, 0)      # ask libtorrent to fetch it ASAP

    deadline = asyncio.get_event_loop().time() if False else None  # placeholder, real timing below
    import time
    start_wait = time.time()
    for idx in range(first_piece, last_piece + 1):
        while not handle.have_piece(idx):
            if time.time() - start_wait > timeout:
                return False
            time.sleep(0.2)
    return True


def _iter_file_range(path: Path, handle, piece_length: int, start: int, end: int):
    """Generator that prioritizes + waits for each chunk's pieces just before
    reading them, then yields bytes straight from disk. Runs in a thread via
    run_in_threadpool so it never blocks the event loop."""
    with open(path, "rb") as f:
        f.seek(start)
        remaining = end - start + 1
        pos = start
        while remaining > 0:
            chunk_end = min(pos + CHUNK - 1, end)
            ok = _wait_for_byte_range(handle, piece_length, pos, chunk_end)
            if not ok:
                # piece never arrived in time (dead swarm / no seeders for
                # that region) — stop the stream rather than hang forever
                break
            to_read = chunk_end - pos + 1
            data = f.read(to_read)
            if not data:
                break
            yield data
            pos += len(data)
            remaining -= len(data)


async def stream_file(path: str, request: Request, job_id: Optional[str] = None):
    file_path = Path(path)
    if file_path.is_dir():
        found = _find_largest_file(file_path)
        if found is None:
            raise HTTPException(404, "no playable file found yet")
        file_path = found

    file_size = file_path.stat().st_size

    # If this is a live/in-progress torrent, use the real final size (from
    # torrent metadata) as Content-Length, and prioritize pieces on demand.
    handle = get_handle(job_id) if job_id else None
    job = get_job(job_id) if job_id else None
    piece_length = job.get("piece_length") if job else None
    total_size = job.get("total_size") if job else None
    if handle is not None and total_size:
        file_size = total_size

    range_header = request.headers.get("range")
    if range_header:
        range_value = range_header.replace("bytes=", "")
        start_str, end_str = (range_value.split("-") + [""])[:2]
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else file_size - 1
    else:
        start = 0
        end = file_size - 1

    end = min(end, file_size - 1)
    content_length = end - start + 1

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(content_length),
        "Content-Type": "video/x-matroska",
    }
    status_code = 206 if range_header else 200

    if handle is not None and piece_length:
        generator = _iter_file_range(file_path, handle, piece_length, start, end)
    else:
        # fully downloaded file, no torrent handle involved — plain read
        def _plain_iter():
            with open(file_path, "rb") as f:
                f.seek(start)
                remaining = content_length
                while remaining > 0:
                    data = f.read(min(CHUNK, remaining))
                    if not data:
                        break
                    yield data
                    remaining -= len(data)
        generator = _plain_iter()

    return StreamingResponse(generator, status_code=status_code, headers=headers)


@router.post("/streaming")
async def stream(payload: TorrentPayload, request: Request, bg: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    existing = await get_by_tmdb_id(db, int(payload.tmdb_id))
    if existing is not None and existing.status in ("complete", "streamable"):
        return await stream_file(existing.file_path, request)

    # Kick off the download and return the job_id immediately — the
    # background task only actually runs once this response is sent.
    job = await start_torrent(payload, bg, db)
    return {
        "job_id": job["job_id"],
        "status": job["status"],
        "message": "download started — poll GET /stream/streaming/{job_id} until streamable, then GET it to play",
    }


@router.get("/streaming/{job_id}")
async def get_stream(job_id: str, request: Request):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "job not found")

    if not job.get("streamable"):
        return {"status": job.get("status"), "progress": job.get("progress"), "ready": False}

    download_path = job.get("download_path") or str(DOWNLOAD_PATH)
    return await stream_file(download_path, request, job_id=job_id)