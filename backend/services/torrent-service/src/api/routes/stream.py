from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.db.database import get_db
from src.core.auth import CurrentUser, get_current_user, get_stream_current_user
from src.core.job_store import get_job
from src.schemas.torrent import StartStreamRequest
from src.services.stream_service import (
    english_subtitle as get_english_subtitle,
    find_english_subtitle,
    start_stream as start_stream_job,
    watch_stream as get_watch_stream,
)

router = APIRouter(prefix="/stream", tags=["stream"])


@router.get("/jobs/{job_id}")
async def stream_job_status(job_id: str, _: CurrentUser = Depends(get_current_user)):
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        **{key: job.get(key) for key in ("status", "progress", "streamable", "error")},
        "has_english_subtitle": job.get("streamable", False) and find_english_subtitle(job) is not None,
    }


@router.post("/start")
async def start_stream(payload: StartStreamRequest, background_tasks: BackgroundTasks, request: Request,
    db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)):
    try:
        return await start_stream_job(payload, background_tasks, db, request.headers.get("Authorization", ""))
    except HTTPException as exc:
        if exc.status_code == 404:
            return {"status": "unavailable"}
        raise


@router.get("/subtitles/{job_id}/english")
async def english_subtitle(job_id: str, _: CurrentUser = Depends(get_stream_current_user)):
    return await get_english_subtitle(job_id)


@router.api_route("/watch/{job_id}", methods=["GET", "HEAD"], include_in_schema=False)
async def watch_stream(job_id: str, request: Request,
    range_header: str | None = Header(default=None, alias="Range"),
    _: CurrentUser = Depends(get_stream_current_user)):

    return await get_watch_stream(job_id, request, range_header)


async def legacy_watch_stream(job_id: str, request: Request,
    range_header: str | None = Header(default=None, alias="Range"),
    _: CurrentUser = Depends(get_current_user)):

    return await get_watch_stream(job_id, request, range_header)


router.add_api_route("/{job_id}", legacy_watch_stream, methods=["GET", "HEAD"], name="stream_media")
