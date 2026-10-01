import asyncio
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from infrastructure.db.database import get_db
from infrastructure.db.repository import create_downloading_record, get_by_tmdb_id
from src.core.config import DOWNLOAD_PATH
from src.core.job_store import all_jobs, get_job, save_job
from src.schemas.torrent import JobResponse, TorrentPayload
from src.services.torrent_service import (
	build_existing_job_response,
	build_queued_job,
	cleanup_stale_movies,
	is_movie_too_large,
	mark_touched,
	run_download,
	validate_magnet,
)

router = APIRouter()
start_lock = asyncio.Lock()


@router.get("/torrent/health")
async def health():
	return {"status": "healthy"}


@router.post("/torrent/start", response_model=JobResponse)
async def start_torrent(payload: TorrentPayload, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
	# Serialize lookup + creation, including repeated requests for an active movie.
	async with start_lock:
		return await _start_torrent(payload, background_tasks, db)


async def _start_torrent(payload, background_tasks, db):
	if not payload.magnet and not payload.torrent_url:
		raise HTTPException(status_code=400, detail="magnet or torrent_url is required")
	if payload.magnet:
		validate_magnet(payload.magnet)
	if not payload.tmdb_id:
		raise HTTPException(status_code=400, detail="tmdb_id is required")

	try:
		tmdb_id_int = int(payload.tmdb_id)
		if tmdb_id_int <= 0:
			raise ValueError()
	except (TypeError, ValueError):
		raise HTTPException(400, "tmdb_id must be a positive integer") from None
	for job in reversed(all_jobs()):
		if str(job.get("payload", {}).get("tmdb_id")) == str(tmdb_id_int) and job.get("status") in {"queued", "downloading", "complete"}:
			if job["status"] != "complete" or Path(job.get("video_path") or job["download_path"]).exists():
				return job

	# Only completed files are safe to reuse without a live torrent handle.
	existing = await get_by_tmdb_id(db, tmdb_id_int)
	if existing is not None and existing.status == "complete" and existing.file_path and Path(existing.file_path).exists():
		return build_existing_job_response(payload, existing)

	if sum(job.get("status") in {"queued", "downloading"} for job in all_jobs()) >= 20:
		raise HTTPException(429, "Download queue is full. Try again shortly.")

	DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)
	if is_movie_too_large(payload.size):
		raise HTTPException(status_code=507, detail="Not enough disk space for this movie")

	if existing is None:
		try:
			await create_downloading_record(
				db,
				tmdb_id=tmdb_id_int,
				title=payload.title,
				year=payload.year,
				source_type="magnet" if payload.magnet else "torrent_url",
				magnet_link=payload.magnet,
				torrent_url=payload.torrent_url,
			)
		except IntegrityError:
			await db.rollback()
			existing = await get_by_tmdb_id(db, tmdb_id_int)
			if existing is None:
				raise HTTPException(500, "Concurrency conflict while creating movie record")
			if existing.status == "complete" and existing.file_path and Path(existing.file_path).exists():
				return build_existing_job_response(payload, existing)
			raise HTTPException(
				status_code=409,
				detail=f"Movie with tmdb_id {tmdb_id_int} is already being downloaded",
			)

	job_id = str(uuid4())
	print(f"-------------------------------------------->>>>>>{job_id}")
	initial_job = build_queued_job(job_id, payload)
	save_job(job_id, initial_job)
	background_tasks.add_task(run_download, job_id, payload, tmdb_id_int)

	return initial_job


@router.get("/torrent/jobs/{job_id}")
async def get_job_endpoint(job_id: str):
	job = get_job(job_id)
	if not job:
		raise HTTPException(status_code=404, detail="job not found")
	return job


@router.get("/torrent/jobs/tmdb/{tmdb_id}")
async def get_jobs_by_tmdb_id(tmdb_id: str):
	return [job for job in all_jobs() if job.get("payload", {}).get("tmdb_id") == tmdb_id]


@router.post("/torrent/touch/{tmdb_id}")
async def touch_movie(tmdb_id: int): #. call this when the stream start to reset the last acccesd var

	await mark_touched(tmdb_id)
	return {"status": "ok", "tmdb_id": tmdb_id}
@router.post("/torrent/cleanup")
async def cleanup(): # this well be running on a schetual in the start of the container and after 24 of it running

	removed = await cleanup_stale_movies()
	return {"removed_count": len(removed), "removed_tmdb_ids": removed}



