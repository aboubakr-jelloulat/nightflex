from asyncio import sleep
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.db.database import get_db
from infrastructure.db.repository import get_by_tmdb_id
from src.api.routes.torrent import DOWNLOAD_PATH, TorrentPayload, start_torrent, get_job_endpoint

router = APIRouter(prefix="/stream", tags=["stream"])

CHUNK = 1024 * 1024


def stream_file(path: str, request: Request) :
    print("streaming ....... ")
    


@router.post("/streaming")
async def stream(payload: TorrentPayload, request: Request, bg: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    existing = await get_by_tmdb_id(db, int(payload.tmdb_id))
    if existing is not None and existing.status in ("complete", "streamable"):
        return stream_file(existing.file_path, request)
    else:
        job = await start_torrent(payload, bg, db)
        print(f"***** job_id: {job["job_id"]}")
        while 1:
            current_job = await get_job_endpoint(job["job_id"])
            print(f"** current_job ** : {current_job.get("job_id")}, progress: {current_job.get("progress")}, status: {current_job.get("status")}, streamable: {current_job.get("streamable")}")
            await sleep(10)

        # if current_job["streamable"]:
        #     return stream_file(current_job["download_path"], request)
        raise HTTPException(409, "not streamable yet, retry")
