import asyncio
from concurrent.futures import ThreadPoolExecutor
import ipaddress
import os
import shutil
import socket
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse
from uuid import uuid4

import httpx
import libtorrent as lt
from fastapi import BackgroundTasks, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.db.database import AsyncSessionLocal
from infrastructure.db.repository import (
	create_downloading_record,
	delete_movie,
	get_by_tmdb_id,
	get_stale_movies,
	mark_completed,
	mark_failed,
	mark_streamable,
	touch_last_accessed,
)
from src.core.config import DOWNLOAD_PATH, STREAM_PROGRESS
from src.core.job_store import all_jobs, get_handle, get_job, remove_handle, save_job, set_handle
from src.schemas.torrent import StartStreamRequest, TorrentPayload

torrent_session = lt.session({
	"download_rate_limit": 0,
	"upload_rate_limit": 0,
	# Let libtorrent use the platform's open-file limit instead of an app cap.
	"connections_limit": 0,
})
torrent_session.listen_on(6881, 6891)
start_lock = asyncio.Lock()

STALE_AFTER_DAYS = 30
MP4_START_BYTES = 10 * 1024 * 1024
MP4_END_BYTES = 15 * 1024 * 1024
DISCOVERY_SERVICE_URL = os.getenv("DISCOVERY_SERVICE_URL", "http://discovery-service:8000").rstrip("/")
DISCOVERY_TIMEOUT = httpx.Timeout(connect=2.0, read=10.0, write=5.0, pool=2.0)
TORRENT_FETCH_TIMEOUT = httpx.Timeout(connect=3.0, read=10.0, write=5.0, pool=2.0)
MAX_TORRENT_FILE_BYTES = 2 * 1024 * 1024
ALLOWED_TORRENT_HOSTS = frozenset({"yts.gg", "yts.mx"})


def validate_magnet(magnet: str) -> None:
	if urlparse(magnet).scheme != "magnet":
		raise HTTPException(status_code=400, detail="magnet must start with magnet:?")


async def resolve_trusted_torrent(tmdb_id: int, authorization: str) -> TorrentPayload:
	"""Resolve a source inside Discovery; browser torrent locations are ignored."""
	try:
		async with httpx.AsyncClient(timeout=DISCOVERY_TIMEOUT, trust_env=False) as client:
			response = await client.post(
				f"{DISCOVERY_SERVICE_URL}/internal/torrent-source",
				headers={"Authorization": authorization},
				json={"tmdb_id": tmdb_id},
			)
	except httpx.HTTPError as exc:
		raise HTTPException(503, "Torrent discovery is unavailable") from exc

	if response.status_code == 404:
		raise HTTPException(404, "No playable torrent is available for this movie")
	if response.status_code != 200:
		raise HTTPException(503, "Torrent discovery is unavailable")
	try:
		payload = TorrentPayload.model_validate(response.json())
	except ValueError as exc:
		raise HTTPException(503, "Torrent discovery returned an invalid source") from exc
	if payload.tmdb_id != str(tmdb_id) or not payload.source or not (payload.magnet or payload.torrent_url):
		raise HTTPException(503, "Torrent discovery returned an invalid source")
	return payload


def validate_torrent_url(torrent_url: str) -> str:
	"""Only fetch the known HTTPS torrent provider at public IP addresses."""
	try:
		url = urlparse(torrent_url)
		host = (url.hostname or "").casefold().rstrip(".")
		port = url.port
		addresses = {item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
	except (OSError, ValueError):
		raise ValueError("Invalid approved torrent source") from None
	if (
		url.scheme != "https" or not host or url.username or url.password
		or port not in {None, 443} or host not in ALLOWED_TORRENT_HOSTS
		or not addresses or any(not ipaddress.ip_address(address).is_global for address in addresses)
	):
		raise ValueError("Invalid approved torrent source")
	return torrent_url


def fetch_torrent_file(torrent_url: str) -> bytes:
	url = validate_torrent_url(torrent_url)
	with httpx.Client(follow_redirects=False, timeout=TORRENT_FETCH_TIMEOUT, trust_env=False) as client:
		for _ in range(4):
			with client.stream("GET", url) as response:
				if response.is_redirect:
					location = response.headers.get("Location")
					if not location:
						raise ValueError("Approved torrent source returned an invalid redirect")
					url = validate_torrent_url(urljoin(url, location))
					continue
				response.raise_for_status()
				if int(response.headers.get("Content-Length", 0) or 0) > MAX_TORRENT_FILE_BYTES:
					raise ValueError("Torrent file is too large")
				content = bytearray()
				for chunk in response.iter_bytes():
					content.extend(chunk)
					if len(content) > MAX_TORRENT_FILE_BYTES:
						raise ValueError("Torrent file is too large")
				return bytes(content)
	raise ValueError("Approved torrent source redirected too many times")


def build_existing_job_response(payload: TorrentPayload, existing) -> dict:
	"""Build a completed/streamable job response for a movie already in the DB."""
	job_id = str(uuid4())
	job = {
		"job_id": job_id,
		"status": existing.status,
		"progress": 100.0,
		"streamable": existing.status == "complete",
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
		"download_path": str(DOWNLOAD_PATH / job_id),
		"payload": payload.model_dump(),
	}


async def start_torrent(payload: StartStreamRequest, background_tasks: BackgroundTasks,
	db: AsyncSession, authorization: str) -> dict:
	"""Reuse a movie or resolve its source only after the user presses Watch."""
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
		return build_existing_job_response(TorrentPayload(
			title=existing.title,
			tmdb_id=str(tmdb_id_int),
			year=existing.year,
			source=existing.source_type,
		), existing)

	trusted_payload = await resolve_trusted_torrent(tmdb_id_int, authorization)
	if trusted_payload.magnet:
		validate_magnet(trusted_payload.magnet)
	# Source lookup happens outside the lock: different movies must not wait for
	# another movie's provider request. The lock only protects DB/job creation.
	async with start_lock:
		return await _start_torrent(tmdb_id_int, trusted_payload, background_tasks, db)


async def _start_torrent(tmdb_id_int: int, trusted_payload: TorrentPayload,
	background_tasks: BackgroundTasks, db: AsyncSession) -> dict:
	for job in reversed(all_jobs()):
		if str(job.get("payload", {}).get("tmdb_id")) == str(tmdb_id_int) and job.get("status") in {"queued", "downloading", "complete"}:
			if job["status"] != "complete" or Path(job.get("video_path") or job["download_path"]).exists():
				return job

	existing = await get_by_tmdb_id(db, tmdb_id_int)
	if existing is not None and existing.status == "complete" and existing.file_path and Path(existing.file_path).exists():
		return build_existing_job_response(trusted_payload, existing)

	if existing is None:
		try:
			await create_downloading_record(
				db,
				tmdb_id=tmdb_id_int,
				title=trusted_payload.title,
				year=trusted_payload.year,
				source_type="magnet" if trusted_payload.magnet else "torrent_url",
				magnet_link=trusted_payload.magnet,
				torrent_url=trusted_payload.torrent_url,
			)
		except IntegrityError:
			await db.rollback()
			existing = await get_by_tmdb_id(db, tmdb_id_int)
			if existing is None:
				raise HTTPException(500, "Concurrency conflict while creating movie record")
			if existing.status == "complete" and existing.file_path and Path(existing.file_path).exists():
				return build_existing_job_response(trusted_payload, existing)
			raise HTTPException(
				status_code=409,
				detail=f"Movie with tmdb_id {tmdb_id_int} is already being downloaded",
			)

	job_id = str(uuid4())
	initial_job = build_queued_job(job_id, trusted_payload)
	save_job(job_id, initial_job)
	background_tasks.add_task(run_download, job_id, trusted_payload, tmdb_id_int)

	return initial_job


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


def _add_torrent(payload: TorrentPayload, save_path: Path) -> lt.torrent_handle:
	if payload.magnet:
		params = lt.parse_magnet_uri(payload.magnet)
		params.save_path = str(save_path)
		params.flags |= lt.torrent_flags.duplicate_is_error
		params.flags &= ~(lt.torrent_flags.auto_managed | lt.torrent_flags.paused)
		handle = torrent_session.add_torrent(params)
	else:
		if not payload.torrent_url:
			raise ValueError("torrent_url is required when magnet is missing")
		with tempfile.NamedTemporaryFile(suffix=".torrent", delete=False) as temp_file:
			temp_file.write(fetch_torrent_file(payload.torrent_url))
			torrent_file_path = Path(temp_file.name)
		try:
			info = lt.torrent_info(str(torrent_file_path))
			params = lt.add_torrent_params()
			params.ti, params.save_path = info, str(save_path)
			params.flags |= lt.torrent_flags.duplicate_is_error
			params.flags &= ~(lt.torrent_flags.auto_managed | lt.torrent_flags.paused)
			handle = torrent_session.add_torrent(params)
		finally:
			torrent_file_path.unlink(missing_ok=True)

	handle.set_sequential_download(True)
	return handle


def _download_torrent_sync(loop, job_id: str, payload: TorrentPayload, job: dict, tmdb_id: int) -> None:
	download_path = Path(job["download_path"])

	def update_job(**updates) -> None:
		job.update(updates)
		save_job(job_id, job)

	def file_info(status) -> tuple[str, str, int | None]:
		# The torrent name can be a folder; store the actual largest video file.
		if not handle.has_metadata():
			return "", "", None
		files = handle.torrent_file().files()
		videos = [i for i in range(files.num_files())
			if Path(files.file_path(i)).suffix.lower() in {".mp4", ".mkv"}]
		if not videos:
			raise ValueError("Torrent contains no MP4 or MKV video")
		index = max(videos, key=lambda i: files.file_size(i))
		path = download_path / files.file_path(index)
		return str(path), path.name, index

	def prioritize_mp4_metadata(index: int) -> tuple[int, int]:
		info = handle.torrent_file()
		files = info.files()
		offset, size, piece_length = files.file_offset(index), files.file_size(index), info.piece_length()
		for start, end in ((0, min(size, MP4_START_BYTES)), (max(0, size - MP4_END_BYTES), size)):
			if start < end:
				for piece in range((offset + start) // piece_length, (offset + end - 1) // piece_length + 1):
					handle.set_piece_deadline(piece, 0)
		return offset // piece_length, (offset + min(size, MP4_START_BYTES) - 1) // piece_length

	def mp4_metadata_ready(file_path: str) -> bool:
		try:
			probe = subprocess.run(
				["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_type",
				 "-of", "default=noprint_wrappers=1:nokey=1", file_path],
				stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=3, check=False,
			)
			return probe.returncode == 0 and probe.stdout.strip() == "video"
		except (OSError, subprocess.TimeoutExpired):
			return False

	update_job(status="downloading", progress=0, streamable=False)
	print(f"job {job_id}: status downloading")
	download_path.mkdir(parents=True, exist_ok=True)

	handle = _add_torrent(payload, download_path)
	set_handle(job_id, handle)

	last_reported_progress = -1
	streamable_set = False
	mp4_start_pieces = None
	last_mp4_probe = 0.0
	last_update_time = time.time()

	while True:
		status = handle.status()
		progress = round(status.progress * 100, 2)
		now = time.time()
		if status.errc.value():
			raise RuntimeError(status.errc.message())
		if progress != last_reported_progress or (now - last_update_time) > 10:
			update_job(
				progress=progress,
				state=status.state.name,
				num_peers=status.num_peers,
				num_seeds=status.num_seeds,
				download_rate=status.download_rate,
				upload_rate=status.upload_rate,
			)
			print(f"job {job_id}: progress {progress}%")
			last_reported_progress = progress
			last_update_time = now

			if not streamable_set and progress >= STREAM_PROGRESS:
				file_path, file_name, file_index = file_info(status)
				if file_name and Path(file_path).is_file():
					ready = True
					if Path(file_path).suffix.lower() == ".mp4" and file_index is not None:
						if mp4_start_pieces is None:
							mp4_start_pieces = prioritize_mp4_metadata(file_index)
						ready = False
						if all(handle.have_piece(piece) for piece in range(mp4_start_pieces[0], mp4_start_pieces[1] + 1)) and now - last_mp4_probe >= 5:
							last_mp4_probe = now
							ready = mp4_metadata_ready(file_path)
					if ready:
						update_job(streamable=True, video_path=file_path)
						streamable_set = True
						print(f"job {job_id}: status streamable (progress {progress}%)")
						_mark_streamable_sync(loop, tmdb_id, file_path, file_name)

		if status.is_finished:
			break
		time.sleep(1)

	update_job(status="complete", progress=100, streamable=True, video_path=file_info(handle.status())[0])
	print(f"job {job_id}: status complete")

	final_status = handle.status()
	file_path, file_name, _ = file_info(final_status)
	size_bytes = getattr(final_status, "total_wanted", None)
	_mark_completed_sync(loop, tmdb_id, file_path, file_name, size_bytes)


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
			if any(str(job.get("payload", {}).get("tmdb_id")) == str(movie.tmdb_id)
				and job.get("status") in {"queued", "downloading"} for job in all_jobs()):
				continue
			if movie.file_path:
				path = Path(movie.file_path)
				try:
					if path.is_dir():
						shutil.rmtree(path, ignore_errors=True)
					elif path.exists():
						path.unlink(missing_ok=True)
						path.with_name(path.name + ".browser.mp4").unlink(missing_ok=True)
				except OSError as exc:
					print(f"cleanup: failed to remove {path}: {exc}")
					continue

			for job in all_jobs():
				if str(job.get("payload", {}).get("tmdb_id")) == str(movie.tmdb_id):
					handle = get_handle(job["job_id"])
					if handle is not None and handle.is_valid():
						torrent_session.remove_torrent(handle)
					remove_handle(job["job_id"])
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
		# Each download gets a worker immediately, without a shared concurrency cap.
		download_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"torrent-{job_id}")
		try:
			await loop.run_in_executor(download_executor, _download_torrent_sync, loop, job_id, payload, job, tmdb_id)
		finally:
			download_executor.shutdown(wait=False)
		print(f"job {job_id}: finished")
	except httpx.HTTPStatusError as exc:
		error_message = f"Torrent source returned HTTP {exc.response.status_code}"
		job.update(status="failed", streamable=False, error=error_message)
		save_job(job_id, job)
		async with AsyncSessionLocal() as db:
			await mark_failed(db, tmdb_id=tmdb_id, error_message=error_message)
		print(f"job {job_id}: failed - {error_message}")
	except Exception as exc:
		error_message = "Torrent download failed"
		job.update(status="failed", streamable=False, error=error_message)
		save_job(job_id, job)
		async with AsyncSessionLocal() as db:
			await mark_failed(db, tmdb_id=tmdb_id, error_message=error_message)
		print(f"job {job_id}: failed - {error_message}")
	finally:
		# Retain the paused handle so an existing MP4 range reader stays valid.
		handle = get_handle(job_id)
		if handle is not None and handle.is_valid():
			handle.pause()
			if job.get("status") == "failed":
				torrent_session.remove_torrent(handle)
				remove_handle(job_id)
