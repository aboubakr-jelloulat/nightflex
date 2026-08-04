from uuid import uuid4
from typing import Optional
import asyncio
import os
from pathlib import Path
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel
from src.infra.redis_client import get_job as get_job_from_redis, save_job

router = APIRouter()
DOWNLOAD_PATH = Path(os.getenv("DOWNLOAD_PATH", "/Users/abdennour/Desktop/nightflex/movies"))
DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)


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
    job = await get_job_from_redis(job_id)
    if not job:
        return

    print(f"job {job_id}: downloading started")
    job["status"] = "downloading"
    job["progress"] = 5
    await save_job(job_id, job)

    await asyncio.sleep(2)
    print(f"job {job_id}: progress 20")
    job["progress"] = 20
    await save_job(job_id, job)

    await asyncio.sleep(2)
    print(f"job {job_id}: progress 40")
    job["progress"] = 40
    await save_job(job_id, job)

    await asyncio.sleep(2)
    print(f"job {job_id}: streamable now")
    job["progress"] = 60
    job["streamable"] = True
    await save_job(job_id, job)

    await asyncio.sleep(2)
    job["progress"] = 100
    job["status"] = "streamable"
    job["streamable"] = True
    await save_job(job_id, job)
    print(f"job {job_id}: finished")


@router.get("/torrent/health")
async def health():
	return {"status": "healthy"}

@router.post("/torrent/start", response_model=JobResponse)
async def start_torrent(payload: TorrentPayload, background_tasks: BackgroundTasks):
	if not payload.magnet and not payload.torrent_url:
		raise HTTPException(status_code=400, detail="magnet or torrent_url is required")
	DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)

	job_id = str(uuid4())
	initial_job = {
		"job_id": job_id,
		"status": "queued",
		"progress": 0,
		"streamable": False,
		"download_path": str(DOWNLOAD_PATH),
		"payload": payload.model_dump(),
	}

	await save_job(job_id, initial_job)
	background_tasks.add_task(run_download, job_id, payload)

	return initial_job

@router.get("/torrent/jobs/{job_id}")
async def get_job(job_id: str):
	job = await get_job_from_redis(job_id)
	if not job:
		raise HTTPException(status_code=404, detail="job not found")
	return job