import asyncio
import json
import uuid
from pathlib import Path
from queue import Empty
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from infrastructure.db.database import get_db
from infrastructure.db.repository import get_by_tmdb_id, mark_cancelled
from src.api.routes.torrent import DOWNLOAD_PATH, TorrentPayload, start_torrent, get_job, save_job
from src.core.job_store import subscribe, unsubscribe
from src.services.remux_on_fly import to_fmp4_stream

router = APIRouter(prefix="/stream", tags=["stream"])

SSE_HEARTBEAT_SECONDS = 15


def find_video_file(job: dict) -> Path | None:
    path = Path(job.get("download_path") or DOWNLOAD_PATH)
    if path.is_file():
        return path
    files = [f for f in path.rglob("*") if f.is_file()]
    return max(files, key=lambda f: f.stat().st_size, default=None)


def existing_video_file(file_path: str | None) -> Path | None:
    if not file_path:
        return None
    return find_video_file({"download_path": file_path})


def public_job_status(job: dict) -> dict:
    """Return only UI-safe state. Magnet URLs and local paths stay private."""
    return {
        "job_id": job.get("job_id"),
        "status": job.get("status", "queued"),
        "progress": job.get("progress", 0),
        "streamable": bool(job.get("streamable", False)),
        "num_peers": job.get("num_peers", 0),
        "num_seeds": job.get("num_seeds", 0),
        "download_rate": job.get("download_rate", 0),
        "error": job.get("error"),
    }

def sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


@router.post("/start")
async def start_stream(payload: TorrentPayload, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    existing = await get_by_tmdb_id(db, int(payload.tmdb_id))

    # Only a completed database record can bypass torrent verification. A
    # streamable record may contain a sparse, incomplete file after the user
    # stopped a download and must be resumed rather than served as complete.
    existing_video = existing_video_file(existing.file_path) if existing else None
    if existing and existing.status == "complete" and existing_video:
        job_id = str(uuid.uuid4())
        save_job(job_id, {"job_id": job_id, "status": "complete", "progress": 100, "streamable": True, "download_path": str(existing_video)})
        return {"job_id": job_id, "status": "ready"}

    if existing and existing.status == "complete":
        await mark_cancelled(db, tmdb_id=existing.tmdb_id)

    job = await start_torrent(payload=payload, background_tasks=background_tasks, db=db)
    return {"job_id": job["job_id"], "status": "downloading"}


@router.post("/jobs/{job_id}/cancel")
async def cancel_stream(job_id: UUID, db: AsyncSession = Depends(get_db)):
    job = get_job(str(job_id))
    if not job:
        raise HTTPException(status_code=404, detail="Stream job not found")
    if job.get("status") not in ("queued", "downloading"):
        return {"cancelled": False, "status": job.get("status")}

    job["status"] = "cancelled"
    job["streamable"] = False
    save_job(str(job_id), job)
    payload = job.get("payload") or {}
    tmdb_id = payload.get("tmdb_id")
    if isinstance(tmdb_id, str) and tmdb_id.isdigit():
        await mark_cancelled(db, tmdb_id=int(tmdb_id))
    return {"cancelled": True, "status": "cancelled"}


@router.get("/jobs/{job_id}")
async def get_stream_status(job_id: UUID):
    job = get_job(str(job_id))
    if not job:
        raise HTTPException(status_code=404, detail="Stream job not found")
    return public_job_status(job)


@router.get("/jobs/{job_id}/events")
async def stream_events(job_id: UUID, request: Request):
    """Push status changes; the video endpoint stays dedicated to video bytes."""
    normalized_job_id = str(job_id)
    if not get_job(normalized_job_id):
        raise HTTPException(status_code=404, detail="Stream job not found")

    subscriber = subscribe(normalized_job_id)

    async def event_generator():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    job = await asyncio.to_thread(subscriber.get, True, SSE_HEARTBEAT_SECONDS)
                except Empty:
                    yield ": keep-alive\n\n"
                    continue
                yield sse_event("status", public_job_status(job))
        finally:
            unsubscribe(normalized_job_id, subscriber)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/watch/{job_id}")
async def watch_stream(job_id: UUID):
    job = get_job(str(job_id))
    if not job:
        raise HTTPException(404, "Job not found")

    if job.get("status") == "failed":
        raise HTTPException(status_code=424, detail="Stream preparation failed")
    if not job.get("streamable", False):
        raise HTTPException(
            status_code=425,
            detail="Stream is still preparing; subscribe to the job event stream before requesting video bytes",
            headers={"Retry-After": "2"},
        )

    video_path = find_video_file(job)
    if not video_path or not video_path.exists():
        raise HTTPException(404, "Video file not found")

    # Chromium does not consistently support Matroska/HEVC. Keep completed
    # MP4s seekable with Range requests, but convert every MKV (partial or
    # complete) to the browser-compatible fMP4 stream.
    if job.get("status") != "complete" or video_path.suffix.lower() != ".mp4":
        # Sparse MP4s are no safer than sparse MKVs: serving their logical
        # Range bytes can expose unwritten holes to the browser. Fragmented
        # MP4 is the progressive path for incomplete or Matroska containers.
        return StreamingResponse(to_fmp4_stream(video_path), media_type="video/mp4", headers={"Cache-Control": "no-cache"})
    return FileResponse(path=video_path, media_type="video/mp4", headers={"Accept-Ranges": "bytes"})



# curl -X GET -D - -o /dev/null -s "http://localhost:8001/api/v1/stream/watch/d40655a3-d1c2-4d48-b1e0-fb35261c00fe"%                                                         ✔  5618  09:05:57 
