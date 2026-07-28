from uuid import uuid4
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

router = APIRouter()

_jobs: dict[str, dict] = {}

class TorrentPayload(BaseModel):
    title: str
    source: str
    magnet: Optional[str] = None
    torrent_url: Optional[str] = None
    identifier: Optional[str] = None
    size: Optional[str] = None
    seeders: Optional[int] = None
    leechers: Optional[int] = None


class JobResponse(BaseModel):
    job_id: str
    status: str
    progress: int = 0
    streamable: bool = False
    payload: TorrentPayload


async def run_download(job_id: str, payload: TorrentPayload):
    _jobs[job_id]["status"] = "downloading"
    _jobs[job_id]["progress"] = 10

    _jobs[job_id]["progress"] = 50
    _jobs[job_id]["progress"] = 100
    _jobs[job_id]["status"] = "streamable"
    _jobs[job_id]["streamable"] = True


@router.get("/torrent/health")
async def health():
    return {"status": "healthy"}


@router.post("/torrent/start", response_model=JobResponse)
async def start_torrent(payload: TorrentPayload, background_tasks: BackgroundTasks):
    if not payload.magnet and not payload.torrent_url:
        raise HTTPException(status_code=400, detail="magnet or torrent_url is required")

    job_id = str(uuid4())
    _jobs[job_id] = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0,
        "streamable": False,
        "payload": payload.model_dump(),
    }
    background_tasks.add_task(run_download, job_id, payload)
    return _jobs[job_id]


@router.get("/torrent/jobs/{job_id}")
async def get_job(job_id: str):
    job = _jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    return job