import asyncio
import shutil
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import httpx
import libtorrent as lt
from fastapi import HTTPException

from infrastructure.db.database import AsyncSessionLocal
from infrastructure.db.repository import mark_completed, mark_failed
from src.core.config import DOWNLOAD_PATH, DOWNLOAD_TIMEOUT_SECONDS, STREAM_PROGRESS
from src.core.job_store import get_job, save_job, set_handle
from src.schemas.torrent import TorrentPayload

torrent_session = lt.session()
torrent_session.listen_on(6881, 6891)


def validate_magnet(magnet: str) -> None:
	if urlparse(magnet).scheme != "magnet":
		raise HTTPException(status_code=400, detail="magnet must start with magnet:?")


def is_movie_too_large(movie_size: str | None) -> bool:
	if not movie_size:
		return False
	s = movie_size.strip().upper()
	multipliers = {"GB": 1024 ** 3, "MB": 1024 ** 2, "KB": 1024}
	for suffix, mult in multipliers.items():
		if s.endswith(suffix):
			needed_bytes = float(s[:-2]) * mult
			break
	else:
		needed_bytes = float(s)
	return int(needed_bytes) > shutil.disk_usage(DOWNLOAD_PATH).free


def build_existing_job_response(payload: TorrentPayload, existing) -> dict:
	"""Build a completed/streamable job response for a movie already in the DB."""
	job_id = str(uuid4())
	job = {
		"job_id": job_id,
		"status": existing.status,
		"progress": 100.0,
		"streamable": existing.status == "streamable",
		"download_path": existing.file_path,
		"payload": payload.model_dump(),
	}
	save_job(job_id, job)
	return job


def build_queued_job(job_id: str, payload: TorrentPayload) -> dict:
	return {
		"job_id": job_id,
		"status": "queued",
		"progress": 0.0,
		"streamable": False,
		"download_path": str(DOWNLOAD_PATH),
		"payload": payload.model_dump(),
	}


def _mark_completed_sync(loop, tmdb_id: int, file_path: str, file_name: str, size_bytes: int | None) -> None:
	async def _run():
		async with AsyncSessionLocal() as db:
			await mark_completed(db, tmdb_id=tmdb_id, file_path=file_path, file_name=file_name, size_bytes=size_bytes)

	asyncio.run_coroutine_threadsafe(_run(), loop).result()


def _mark_failed_sync(loop, tmdb_id: int, error_message: str) -> None:
	async def _run():
		async with AsyncSessionLocal() as db:
			await mark_failed(db, tmdb_id=tmdb_id, error_message=error_message)

	asyncio.run_coroutine_threadsafe(_run(), loop).result()


def _add_torrent(payload: TorrentPayload) -> lt.torrent_handle:
	if payload.magnet:
		handle = lt.add_magnet_uri(torrent_session, payload.magnet, {"save_path": str(DOWNLOAD_PATH)})
	else:
		if not payload.torrent_url:
			raise ValueError("torrent_url is required when magnet is missing")
		with httpx.Client(follow_redirects=True, timeout=60.0) as client:
			response = client.get(payload.torrent_url)
			response.raise_for_status()
			with tempfile.NamedTemporaryFile(suffix=".torrent", delete=False) as temp_file:
				temp_file.write(response.content)
				torrent_file_path = Path(temp_file.name)
		try:
			info = lt.torrent_info(str(torrent_file_path))
			handle = torrent_session.add_torrent({"ti": info, "save_path": str(DOWNLOAD_PATH)})
		finally:
			torrent_file_path.unlink(missing_ok=True)

	handle.set_sequential_download(True)
	return handle


def _download_torrent_sync(loop, job_id: str, payload: TorrentPayload, job: dict, tmdb_id: int) -> None:
	def update_job(**updates) -> None:
		job.update(updates)
		save_job(job_id, job)

	update_job(status="downloading", progress=0, streamable=False)
	DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)

	handle = _add_torrent(payload)
	set_handle(job_id, handle)

	last_reported_progress = -1
	streamable_set = False
	last_update_time = start_time = time.time()

	while True:
		status = handle.status()
		progress = round(status.progress * 100, 2)
		now = time.time()

		if progress != last_reported_progress or (now - last_update_time) > 10:
			update_job(
				progress=progress,
				state=status.state.name,
				num_peers=status.num_peers,
				num_seeds=status.num_seeds,
				download_rate=status.download_rate,
				upload_rate=status.upload_rate,
			)
			last_reported_progress = progress
			last_update_time = now

			if not streamable_set and progress >= STREAM_PROGRESS:
				update_job(streamable=True)
				streamable_set = True

		if progress >= 100:
			break
		if now - start_time > DOWNLOAD_TIMEOUT_SECONDS:
			raise TimeoutError(f"Torrent download timed out after {DOWNLOAD_TIMEOUT_SECONDS} seconds")

		time.sleep(1)

	update_job(status="streamable", progress=100, streamable=True)

	final_status = handle.status()
	file_name = getattr(final_status, "name", "") or ""
	file_path = str(DOWNLOAD_PATH / file_name) if file_name else str(DOWNLOAD_PATH)
	size_bytes = getattr(final_status, "total_wanted", None)
	_mark_completed_sync(loop, tmdb_id, file_path, file_name, size_bytes)


async def run_download(job_id: str, payload: TorrentPayload, tmdb_id: int):
	job = get_job(job_id)
	if not job:
		return
	try:
		loop = asyncio.get_running_loop()
		await asyncio.to_thread(_download_torrent_sync, loop, job_id, payload, job, tmdb_id)
	except httpx.HTTPStatusError as exc:
		error_message = f"torrent_url returned HTTP {exc.response.status_code}: {exc.request.url}"
		job.update(status="failed", error=error_message)
		save_job(job_id, job)
		async with AsyncSessionLocal() as db:
			await mark_failed(db, tmdb_id=tmdb_id, error_message=error_message)
	except Exception as exc:
		error_message = str(exc)
		job.update(status="failed", error=error_message)
		save_job(job_id, job)
		async with AsyncSessionLocal() as db:
			await mark_failed(db, tmdb_id=tmdb_id, error_message=error_message)