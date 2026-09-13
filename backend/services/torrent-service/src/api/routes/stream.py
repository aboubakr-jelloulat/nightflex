import asyncio
import mimetypes
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from infrastructure.db.database import get_db
from infrastructure.db.repository import get_by_tmdb_id
from src.api.routes.torrent import DOWNLOAD_PATH, TorrentPayload, start_torrent, get_job, save_job
from src.services.remux_on_fly import mkv_to_fmp4_stream

router = APIRouter(prefix="/stream", tags=["stream"])

WAIT_TIMEOUT = 300   # give up after 5 min
POLL_INTERVAL = 3    # check every 3s


def find_video_file(job: dict) -> Path | None:
    path = Path(job.get("download_path") or DOWNLOAD_PATH)
    if path.is_file():
        return path
    files = [f for f in path.rglob("*") if f.is_file()]
    return max(files, key=lambda f: f.stat().st_size, default=None)


@router.post("/start")
async def start_stream(payload: TorrentPayload, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    existing = await get_by_tmdb_id(db, int(payload.tmdb_id))
    
    if existing and existing.status in ("complete", "streamable"):
        job_id = str(uuid.uuid4())
        save_job(job_id, {"job_id": job_id, "status": "ready", "streamable": True, "download_path": existing.file_path})
        return {"job_id": job_id, "status": "ready"}

    job = await start_torrent(payload=payload, background_tasks=background_tasks, db=db)
    return {"job_id": job["job_id"], "status": "downloading"}


@router.get("/watch/{job_id}")
async def watch_stream(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")

    waited = 0
    while not job.get("streamable", False):
        if job.get("status") == "failed":
            raise HTTPException(500, f"Download failed: {job.get('error', 'unknown error')}")
        if waited >= WAIT_TIMEOUT:
            raise HTTPException(408, "Timed out waiting for stream to become ready")

        await asyncio.sleep(POLL_INTERVAL)
        waited += POLL_INTERVAL
        job = get_job(job_id)
        if not job:
            raise HTTPException(404, "Job disappeared")

    video_path = find_video_file(job)
    if not video_path or not video_path.exists():
        raise HTTPException(404, "Video file not found")

    print(f"************ video file: {video_path} \n************ media type: {mimetypes.guess_type(video_path.name)[0]}")

    if video_path.suffix.lower() == ".mkv":
        return StreamingResponse(mkv_to_fmp4_stream(video_path), media_type="video/mp4", headers={"Cache-Control": "no-cache"})
    else:
        return FileResponse(path=video_path, media_type="video/mp4", headers={"Accept-Ranges": "bytes"})



# curl -X GET -D - -o /dev/null -s "http://localhost:8001/api/v1/stream/watch/d40655a3-d1c2-4d48-b1e0-fb35261c00fe"%                                                         ✔  5618  09:05:57 

