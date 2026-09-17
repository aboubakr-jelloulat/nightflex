import asyncio
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from infrastructure.db.database import get_db
from infrastructure.db.repository import create_downloading_record, get_by_tmdb_id, prepare_download
from src.core.config import DOWNLOAD_PATH
from src.core.job_store import all_jobs, get_job, has_handle, save_job
from src.schemas.torrent import JobResponse, TorrentPayload
from src.services.torrent_service import (
	build_queued_job,
	cleanup_stale_movies,
	is_movie_too_large,
	mark_touched,
	run_download,
	validate_magnet,
)

router = APIRouter()


def resume_root(file_path: str | None, file_name: str | None, fallback: Path) -> Path:
	"""Return libtorrent's save root, never the torrent's internal folder."""
	if not file_path:
		return fallback
	path = Path(file_path)
	if file_name:
		# Older records stored ``save_root / torrent_name``. Reopening that as
		# save_root creates ``torrent_name/torrent_name`` on every refresh.
		while path.name == file_name:
			path = path.parent
		return path
	return path if path.is_dir() else path.parent


def allocated_bytes(path: Path) -> int:
	"""Best-effort recovery for old rows that predate progress persistence."""
	if not path.exists():
		return 0
	files = [path] if path.is_file() else path.rglob("*")
	return sum(
		item.stat().st_blocks * 512
		for item in files
		if item.is_file() and item.name != ".nightflex.fastresume"
	)


@router.get("/torrent/health")
async def health():
	return {"status": "healthy"}


@router.post("/torrent/start", response_model=JobResponse)
async def start_torrent(payload: TorrentPayload, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
	if not payload.magnet and not payload.torrent_url:
		raise HTTPException(status_code=400, detail="magnet or torrent_url is required")
	if payload.magnet:
		validate_magnet(payload.magnet)
	if not payload.tmdb_id:
		raise HTTPException(status_code=400, detail="tmdb_id is required")

	tmdb_id_int = int(payload.tmdb_id)
	# A browser retry, SSE reconnect, or a second tab must attach to the
	# existing torrent job. Starting the same info-hash twice lets one worker
	# remove the shared libtorrent handle out from under the other.
	stopping_job_id: str | None = None
	for active_job in all_jobs():
		active_payload = active_job.get("payload") or {}
		if str(active_payload.get("tmdb_id")) != str(tmdb_id_int):
			continue
		if active_job.get("status") in {"queued", "downloading"}:
			return active_job
		if active_job.get("status") == "cancelled" and has_handle(active_job["job_id"]):
			stopping_job_id = active_job["job_id"]

	if stopping_job_id:
		# Cancellation is observed by the worker at most once per second. Do not
		# add the same info-hash during that short window: removing the old handle
		# would invalidate the new job.
		deadline = asyncio.get_running_loop().time() + 2
		while has_handle(stopping_job_id) and asyncio.get_running_loop().time() < deadline:
			await asyncio.sleep(0.1)
		if has_handle(stopping_job_id):
			raise HTTPException(status_code=409, detail="Previous stream is still stopping; retry shortly")

	# Completed files are handled by the stream route after it verifies the file
	# exists. Every incomplete record resumes into its previous save directory.
	existing = await get_by_tmdb_id(db, tmdb_id_int)
	if existing and existing.status != "complete":
		# A search result can choose a different release for the same TMDB title on
		# a later visit. Libtorrent must receive the *original* info-hash to reuse
		# verified pieces and the fast-resume sidecar; otherwise a valid resume is
		# indistinguishable from a brand-new download. Keep the persisted source
		# authoritative until this incomplete download is finished or removed.
		if existing.magnet_link:
			payload = payload.model_copy(update={"magnet": existing.magnet_link, "torrent_url": None})
		elif existing.torrent_url:
			payload = payload.model_copy(update={"magnet": None, "torrent_url": existing.torrent_url})

	DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)
	if is_movie_too_large(payload.size):
		raise HTTPException(status_code=507, detail="Not enough disk space for this movie")

	resume_path = DOWNLOAD_PATH / str(tmdb_id_int)
	if existing is None:
		try:
			existing = await create_downloading_record(
				db,
				tmdb_id=tmdb_id_int,
				title=payload.title,
				year=payload.year,
				source_type="magnet" if payload.magnet else "torrent_url",
				magnet_link=payload.magnet,
				torrent_url=payload.torrent_url,
				file_path=str(resume_path),
			)
		except IntegrityError:
			await db.rollback()
			existing = await get_by_tmdb_id(db, tmdb_id_int)
			if existing is None:
				raise HTTPException(500, "Concurrency conflict while creating movie record")

	resume_path = resume_root(existing.file_path, existing.file_name, resume_path)
	await prepare_download(db, tmdb_id=tmdb_id_int, file_path=str(resume_path))

	job_id = str(uuid4())
	print(f"-------------------------------------------->>>>>>{job_id}")
	stored_total = existing.size_bytes if existing else None
	stored_downloaded = (
		existing.downloaded_bytes
		if existing and (existing.downloaded_bytes or 0) > 0
		else allocated_bytes(resume_path) if existing else 0
	)
	initial_job = build_queued_job(job_id, payload, resume_path, stored_downloaded, stored_total)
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
