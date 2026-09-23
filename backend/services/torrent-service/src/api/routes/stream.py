import asyncio
import mimetypes
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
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


def find_video_file(job: dict) -> Path | None:
    path = Path(job.get("download_path") or DOWNLOAD_PATH)
    if path.is_file():
        return path
    files = [file for file in path.rglob("*") if file.is_file()]
    return max(files, key=lambda file: file.stat().st_size, default=None)


def find_english_subtitle(job: dict) -> Path | None:
    video = find_video_file(job)
    if not video:
        return None
    for file in video.parent.rglob("*"):
        name = file.name.lower()
        if file.is_file() and file.suffix.lower() in {".srt", ".vtt"} and ("english" in name or ".en." in name or "_en." in name):
            return file
    return None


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


@router.get("/watch/{job_id}")
async def watch_stream(job_id: str, _: CurrentUser = Depends(get_current_user)):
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
    return FileResponse(path=video_path, media_type="video/mp4", headers={"Accept-Ranges": "bytes"})
