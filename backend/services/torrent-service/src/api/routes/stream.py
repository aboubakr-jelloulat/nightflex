from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.db.database import get_db
from src.core.auth import CurrentUser, get_current_user
from src.schemas.torrent import TorrentPayload
from src.services.stream_service import (
    english_subtitle as get_english_subtitle,
    start_stream as start_stream_job,
    watch_stream as get_watch_stream,
)

router = APIRouter(prefix="/stream", tags=["stream"])


@router.post("/start")
async def start_stream(payload: TorrentPayload, background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)):

    return await start_stream_job(payload, background_tasks, db)


@router.get("/subtitles/{job_id}/english")
async def english_subtitle(job_id: str, _: CurrentUser = Depends(get_current_user)):
    return await get_english_subtitle(job_id)


@router.api_route("/watch/{job_id}", methods=["GET", "HEAD"], include_in_schema=False)
async def watch_stream(job_id: str, request: Request,
    range_header: str | None = Header(default=None, alias="Range"),_: CurrentUser = Depends(get_current_user)):

    return await get_watch_stream(job_id, request, range_header)


router.add_api_route("/{job_id}", watch_stream, methods=["GET", "HEAD"], name="stream_media")
