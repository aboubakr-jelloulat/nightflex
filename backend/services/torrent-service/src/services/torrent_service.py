import asyncio
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import httpx
import libtorrent as lt
from fastapi import HTTPException

from infrastructure.db.database import AsyncSessionLocal
from infrastructure.db.repository import (
	delete_movie,
	get_stale_movies,
	mark_completed,
	mark_cancelled,
	mark_failed,
	mark_streamable,
	touch_last_accessed,
	update_download_progress,
)
from src.core.config import DOWNLOAD_PATH, DOWNLOAD_TIMEOUT_SECONDS, STREAM_PROGRESS
from src.core.job_store import get_job, remove_handle, save_job, set_handle
from src.schemas.torrent import TorrentPayload

torrent_session = lt.session()
torrent_session.listen_on(6881, 6891)

STALE_AFTER_DAYS = 30
RESUME_FILE_NAME = ".nightflex.fastresume"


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


def is_progressively_playable(file_path: str) -> bool:
	"""Verify that FFmpeg can read the available beginning of this media file.

	Torrent completion percentage is not a media readiness signal: an MP4 with
	its ``moov`` atom at the end has no usable metadata until its final pieces
	are downloaded.  Reporting that file as streamable makes the API return a
	200 response with an empty body, which is exactly the browser hang we saw.
	"""
	try:
		result = subprocess.run(
			[
				"ffmpeg", "-v", "error", "-i", file_path,
				"-map", "0:v:0", "-frames:v", "1", "-f", "null", "-",
			],
			stdin=subprocess.DEVNULL,
			stdout=subprocess.DEVNULL,
			stderr=subprocess.DEVNULL,
			timeout=4,
			check=False,
		)
		return result.returncode == 0
	except (OSError, subprocess.TimeoutExpired):
		return False


def media_file_in(torrent_path: str) -> Path | None:
	"""Select the largest actual video inside this torrent's own path."""
	path = Path(torrent_path)
	if path.is_file():
		return path
	if not path.is_dir():
		return None
	video_extensions = {".mkv", ".mp4", ".m4v", ".mov", ".webm", ".avi"}
	return max(
		(file for file in path.rglob("*") if file.is_file() and file.suffix.lower() in video_extensions),
		key=lambda file: file.stat().st_size,
		default=None,
	)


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


def build_queued_job(
	job_id: str,
	payload: TorrentPayload,
	download_path: Path,
	downloaded_bytes: int | None = None,
	size_bytes: int | None = None,
) -> dict:
	progress = (downloaded_bytes / size_bytes * 100) if downloaded_bytes and size_bytes else 0.0
	return {
		"job_id": job_id,
		"status": "queued",
		"progress": round(progress, 2),
		"streamable": False,
		"download_path": str(download_path),
		"payload": payload.model_dump(),
	}


def _mark_completed_sync(loop, tmdb_id: int, file_path: str, file_name: str, size_bytes: int | None) -> None:
	async def _run():
		async with AsyncSessionLocal() as db:
			await mark_completed(db, tmdb_id=tmdb_id, file_path=file_path, file_name=file_name, size_bytes=size_bytes)

	asyncio.run_coroutine_threadsafe(_run(), loop).result()


def _mark_streamable_sync(loop, tmdb_id: int, file_path: str, file_name: str) -> None:
	async def _run():
		async with AsyncSessionLocal() as db:
			await mark_streamable(db, tmdb_id=tmdb_id, file_path=file_path, file_name=file_name)

	asyncio.run_coroutine_threadsafe(_run(), loop).result()


def _mark_cancelled_sync(loop, tmdb_id: int) -> None:
	async def _run():
		async with AsyncSessionLocal() as db:
			await mark_cancelled(db, tmdb_id=tmdb_id)

	asyncio.run_coroutine_threadsafe(_run(), loop).result()


def _update_progress_sync(loop, tmdb_id: int, downloaded_bytes: int, size_bytes: int | None) -> None:
	async def _run():
		async with AsyncSessionLocal() as db:
			await update_download_progress(
				db,
				tmdb_id=tmdb_id,
				downloaded_bytes=downloaded_bytes,
				size_bytes=size_bytes,
			)

	asyncio.run_coroutine_threadsafe(_run(), loop).result()


def _resume_file(save_path: Path) -> Path:
	return save_path / RESUME_FILE_NAME


def _load_resume_data(save_path: Path, payload: TorrentPayload) -> lt.add_torrent_params | None:
	resume_file = _resume_file(save_path)
	if not resume_file.is_file():
		# Recover snapshots written under a mistakenly nested torrent directory
		# by the older resume implementation. New snapshots always live at the
		# stable save root.
		resume_file = next(iter(sorted(save_path.rglob(RESUME_FILE_NAME), key=lambda path: path.stat().st_mtime, reverse=True)), resume_file)
	if not resume_file.is_file():
		return None
	try:
		params = lt.read_resume_data(resume_file.read_bytes())
		if payload.magnet:
			magnet_params = lt.parse_magnet_uri(payload.magnet)
			if params.info_hashes != magnet_params.info_hashes:
				return None
			# Resume files deliberately do not persist the magnet URL. Restore it
			# so libtorrent can retrieve metadata while retaining verified pieces.
			params.url = payload.magnet
		params.save_path = str(save_path)
		return params
	except Exception as exc:
		# A corrupt sidecar must not prevent a user from downloading again.
		print(f"resume data ignored for {save_path}: {exc}")
		return None


def _save_resume_data(handle: lt.torrent_handle, save_path: Path) -> None:
	try:
		# Python libtorrent 2.1 exposes write_resume_data() as a bencodable
		# dictionary (rather than add_torrent_params as in the C++ examples).
		resume_data = lt.bencode(handle.write_resume_data())
		resume_file = _resume_file(save_path)
		temporary_file = resume_file.with_suffix(".tmp")
		temporary_file.write_bytes(resume_data)
		temporary_file.replace(resume_file)
	except Exception as exc:
		# Downloading must stay available even if a resume snapshot cannot be saved.
		print(f"could not save resume data for {save_path}: {exc}")


def _add_torrent(payload: TorrentPayload, save_path: Path) -> tuple[lt.torrent_handle, bool]:
	resume_params = _load_resume_data(save_path, payload)
	if resume_params is not None:
		handle = torrent_session.add_torrent(resume_params)
		handle.set_sequential_download(True)
		return handle, True

	if payload.magnet:
		handle = lt.add_magnet_uri(torrent_session, payload.magnet, {"save_path": str(save_path)})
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
			handle = torrent_session.add_torrent({"ti": info, "save_path": str(save_path)})
		finally:
			torrent_file_path.unlink(missing_ok=True)

	handle.set_sequential_download(True)
	return handle, False


def _download_torrent_sync(loop, job_id: str, payload: TorrentPayload, job: dict, tmdb_id: int) -> None:
	download_path = Path(job["download_path"])

	def is_cancelled() -> bool:
		current = get_job(job_id)
		return current is None or current.get("status") == "cancelled"

	def update_job(**updates) -> bool:
		if is_cancelled():
			return False
		job.update(updates)
		save_job(job_id, job)
		return True

	def file_info(status) -> tuple[str, str]:
		file_name = getattr(status, "name", "") or ""
		file_path = str(download_path / file_name) if file_name else str(download_path)
		return file_path, file_name

	def stop_cancelled_download(handle: lt.torrent_handle) -> None:
		_save_resume_data(handle, download_path)
		torrent_session.remove_torrent(handle)
		remove_handle(job_id)
		# Keep the partially downloaded pieces. Adding the same torrent with this
		# save path lets libtorrent hash-check and resume rather than restart.
		# Repeat the DB write to win a race with a streamable-status update.
		_mark_cancelled_sync(loop, tmdb_id)

	if not update_job(status="downloading", progress=job.get("progress", 0.0), streamable=False):
		return
	print(f"job {job_id}: status downloading")
	download_path.mkdir(parents=True, exist_ok=True)

	handle, restored_from_resume_data = _add_torrent(payload, download_path)
	set_handle(job_id, handle)
	if is_cancelled():
		stop_cancelled_download(handle)
		return

	last_reported_progress = -1
	streamable_set = False
	next_stream_probe_at = 0.0
	forced_legacy_recheck = restored_from_resume_data
	last_update_time = start_time = time.time()

	while True:
		if is_cancelled():
			stop_cancelled_download(handle)
			return
		status = handle.status()
		# Older jobs created before fast-resume data existed still keep their
		# sparse files. Once metadata arrives, hash-check them before fetching.
		if not forced_legacy_recheck and handle.has_metadata():
			try:
				handle.force_recheck()
				forced_legacy_recheck = True
				# Preserve the stored progress in the UI while libtorrent verifies
				# the old pieces; the next status reflects verified progress.
				time.sleep(1)
				continue
			except Exception as exc:
				print(f"could not recheck {job_id}: {exc}")
		progress = round(status.progress * 100, 2)
		state_name = status.state.name
		# Metadata/recheck phases report zero even when we have a persisted
		# partial file. Do not regress the visible resume progress during them.
		if progress == 0 and job.get("progress", 0) > 0 and state_name in {"downloading_metadata", "checking_files"}:
			progress = job["progress"]
		now = time.time()

		if progress != last_reported_progress or (now - last_update_time) > 10:
			if not update_job(
				progress=progress,
				state=state_name,
				num_peers=status.num_peers,
				num_seeds=status.num_seeds,
				download_rate=status.download_rate,
				upload_rate=status.upload_rate,
			):
				stop_cancelled_download(handle)
				return
			print(f"job {job_id}: progress {progress}%")
			total_wanted = int(getattr(status, "total_wanted", 0) or 0)
			if total_wanted > 0 and state_name not in {"downloading_metadata", "checking_files"}:
				_update_progress_sync(
					loop,
					tmdb_id,
					int(getattr(status, "total_wanted_done", 0) or 0),
					total_wanted,
				)
			_save_resume_data(handle, download_path)
			last_reported_progress = progress
			last_update_time = now


		# Probe at a bounded interval, independent of percentage updates. This
		# avoids repeatedly spawning FFmpeg while a fast torrent is downloading.
		if not streamable_set and progress >= STREAM_PROGRESS and now >= next_stream_probe_at:
			next_stream_probe_at = now + 10
			torrent_path, _ = file_info(status)
			video_path = media_file_in(torrent_path)
			if video_path and is_progressively_playable(str(video_path)):
				if not update_job(streamable=True, download_path=str(video_path)):
					stop_cancelled_download(handle)
					return
				streamable_set = True
				print(f"job {job_id}: status streamable (verified at {progress}%)")
				_mark_streamable_sync(loop, tmdb_id, str(video_path), video_path.name)

		if progress >= 100:
			break
		if now - start_time > DOWNLOAD_TIMEOUT_SECONDS:
			raise TimeoutError(f"Torrent download timed out after {DOWNLOAD_TIMEOUT_SECONDS} seconds")

		time.sleep(1)

	final_status = handle.status()
	torrent_path, _ = file_info(final_status)
	video_path = media_file_in(torrent_path)
	if not video_path:
		raise RuntimeError("Torrent completed without a playable video file")
	size_bytes = getattr(final_status, "total_wanted", None)
	_mark_completed_sync(loop, tmdb_id, str(video_path), video_path.name, size_bytes)
	# Publish completion only after the concrete video path is available. The
	# old order exposed a completed job before /watch could find its file, so
	# the browser consumed its two retries on 404 responses.
	if not update_job(status="complete", progress=100, streamable=True, download_path=str(video_path)):
		return
	remove_handle(job_id)
	_resume_file(download_path).unlink(missing_ok=True)
	print(f"job {job_id}: status complete")


async def mark_touched(tmdb_id: int) -> None:
	"""Call when the streaming service starts serving a movie, to reset its 30-day clock."""
	async with AsyncSessionLocal() as db:
		await touch_last_accessed(db, tmdb_id=tmdb_id)


async def cleanup_stale_movies() -> list[int]: # this well delete the movie and the db after 30 days

	cutoff = datetime.now(timezone.utc) - timedelta(days=STALE_AFTER_DAYS)
	removed: list[int] = []

	async with AsyncSessionLocal() as db:
		stale = await get_stale_movies(db, older_than=cutoff)

		for movie in stale:
			if movie.file_path:
				path = Path(movie.file_path)
				try:
					if path.is_dir():
						shutil.rmtree(path, ignore_errors=True)
					elif path.exists():
						path.unlink(missing_ok=True)
				except OSError as exc:
					print(f"cleanup: failed to remove {path}: {exc}")
					continue

			await delete_movie(db, tmdb_id=movie.tmdb_id)
			removed.append(movie.tmdb_id)
			print(f"cleanup: removed stale movie tmdb_id={movie.tmdb_id}")

	return removed


async def run_download(job_id: str, payload: TorrentPayload, tmdb_id: int):
	job = get_job(job_id)
	if not job:
		return
	try:
		loop = asyncio.get_running_loop()
		await asyncio.to_thread(_download_torrent_sync, loop, job_id, payload, job, tmdb_id)
		print(f"job {job_id}: finished")
	except httpx.HTTPStatusError as exc:
		error_message = f"torrent_url returned HTTP {exc.response.status_code}: {exc.request.url}"
		job.update(status="failed", error=error_message)
		save_job(job_id, job)
		async with AsyncSessionLocal() as db:
			await mark_failed(db, tmdb_id=tmdb_id, error_message=error_message)
		print(f"job {job_id}: failed - {error_message}")
	except Exception as exc:
		if (current := get_job(job_id)) and current.get("status") == "cancelled":
			print(f"job {job_id}: cancelled")
			return
		error_message = str(exc)
		job.update(status="failed", error=error_message)
		save_job(job_id, job)
		async with AsyncSessionLocal() as db:
			await mark_failed(db, tmdb_id=tmdb_id, error_message=error_message)
		print(f"job {job_id}: failed - {error_message}")
