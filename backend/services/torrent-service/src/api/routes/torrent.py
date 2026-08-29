import asyncio
import os
import re
import tempfile
import shutil
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from typing import Optional, Dict
from uuid import uuid4
import httpx
import libtorrent as lt
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError   # <-- ADDED for race condition

from infrastructure.db.database import AsyncSessionLocal, get_db
from infrastructure.db.keys import extract_info_hash, info_hash_from_torrent_url
from infrastructure.db.repository import (
    create_downloading_record,
    get_by_tmdb_id,
    mark_completed,
    mark_failed,
    touch_last_accessed,
)


class TorrentPayload(BaseModel):
	title: str
	source: str
	magnet: Optional[str] = None
	torrent_url: Optional[str] = None
	identifier: Optional[str] = None
	size: Optional[str] = None
	seeders: Optional[int] = None
	leechers: Optional[int] = None
	poster: str
	tmdb_id: Optional[str] = None
	year: Optional[int] = None


class JobResponse(BaseModel):
	job_id: str
	status: str
	progress: float = 0.0
	streamable: bool = False
	payload: TorrentPayload


_job_store: Dict[str, dict] = {}


def get_job(job_id: str) -> Optional[dict]:
    """Get job from in-memory store"""
    return _job_store.get(job_id)

async def save_job(job_id: str, job_data: dict) -> None:
    """Save job to in-memory store"""
    _job_store[job_id] = job_data.copy()

router = APIRouter()

# --- UPDATED: proper session settings dict instead of deprecated listen_on(),
# plus DHT/LSD/UPnP/NAT-PMP enabled so the client can actually find peers,
# and DHT bootstrap routers added. ---
torrent_session = lt.session({
    "listen_interfaces": "0.0.0.0:6881",
    "enable_dht": True,
    "enable_lsd": True,
    "enable_upnp": True,
    "enable_natpmp": True,
})
torrent_session.add_dht_router("router.bittorrent.com", 6881)
torrent_session.add_dht_router("router.utorrent.com", 6881)
torrent_session.add_dht_router("dht.transmissionbt.com", 6881)

DOWNLOAD_PATH = Path(os.getenv("DOWNLOAD_PATH", "/tmp/nightflex/movies"))
DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)

_BTIH_HEX_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_BTIH_BASE32_RE = re.compile(r"^[A-Z2-7]{32}$")

_torrent_handles: Dict[str, lt.torrent_handle] = {} # this for bob to acess each handle via job_id


def get_handle(job_id: str) -> Optional[lt.torrent_handle]:
    """Expose the live torrent handle so the stream route can prioritize pieces."""
    return _torrent_handles.get(job_id)


def _validate_magnet(magnet: str) -> None:
    parsed = urlparse(magnet)
    if parsed.scheme != "magnet":
        raise HTTPException(status_code=400, detail="magnet must start with magnet:?")
    query = parse_qs(parsed.query)
    xt_values = query.get("xt") or []
    if not xt_values:
        raise HTTPException(status_code=400, detail="magnet is missing xt=urn:btih:<info-hash>")
    xt_value = xt_values[0]
    if not xt_value.startswith("urn:btih:"):
        raise HTTPException(status_code=400, detail="magnet must contain xt=urn:btih:<info-hash>")
    info_hash = xt_value.removeprefix("urn:btih:").strip()
    if not info_hash or not (_BTIH_HEX_RE.fullmatch(info_hash) or _BTIH_BASE32_RE.fullmatch(info_hash.upper())):
        raise HTTPException(status_code=400, detail="magnet contains an invalid info-hash")


def _resolve_info_hash(payload: TorrentPayload) -> str:
    """Best-effort dedupe key for the torrent source itself."""
    if payload.magnet:
        return extract_info_hash(payload.magnet)
    return info_hash_from_torrent_url(payload.torrent_url)


def _persist_job(loop: asyncio.AbstractEventLoop, job_id: str, job: dict, **updates) -> None:
    job.update(updates)
    future = asyncio.run_coroutine_threadsafe(save_job(job_id, job.copy()), loop)
    future.result()


def _mark_completed_sync(loop: asyncio.AbstractEventLoop, tmdb_id: int, file_path: str, file_name: str, size_bytes: int | None) -> None:
    async def _run():
        async with AsyncSessionLocal() as db:
            await mark_completed(db, tmdb_id=tmdb_id, file_path=file_path, file_name=file_name, size_bytes=size_bytes)

    future = asyncio.run_coroutine_threadsafe(_run(), loop)
    future.result()


def _mark_failed_sync(loop: asyncio.AbstractEventLoop, tmdb_id: int, error_message: str) -> None:
    async def _run():
        async with AsyncSessionLocal() as db:
            await mark_failed(db, tmdb_id=tmdb_id, error_message=error_message)

    future = asyncio.run_coroutine_threadsafe(_run(), loop)
    future.result()


def _download_torrent_sync(loop: asyncio.AbstractEventLoop, job_id: str, payload: TorrentPayload, job: dict, tmdb_id: int) -> None:
    last_logged_status = None
    last_logged_progress = None

    def update_job(**updates) -> None:
        _persist_job(loop, job_id, job, **updates)

    # --- UPDATED: log now prints peers/seeds/state/rate so stalls are visible ---
    def log_progress(status: str | None = None, progress: int | None = None, **kwargs) -> None:
        nonlocal last_logged_status, last_logged_progress
        if status is not None and status != last_logged_status:
            print(f"job {job_id}: status {status}")
            last_logged_status = status
        if progress is not None and progress != last_logged_progress:
            print(
                f"job {job_id}: progress {progress}% "
                f"peers={kwargs.get('num_peers')} seeds={kwargs.get('num_seeds')} "
                f"state={kwargs.get('state')} down={kwargs.get('download_rate')}B/s"
            )
            last_logged_progress = progress

    update_job(status="downloading", progress=0, streamable=False)
    log_progress(status="downloading", progress=0)
    DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)
    print("****************  derna mkdir hahahah   *********")
    if payload.magnet:
        handle = lt.add_magnet_uri(torrent_session,payload.magnet,{"save_path": str(DOWNLOAD_PATH)})
        handle.set_sequential_download(True)
    else:
        if not payload.torrent_url:
            raise ValueError("torrent_url is required when magnet is missing")

        torrent_file_path: Path | None = None
        with httpx.Client(follow_redirects=True, timeout=60.0) as client:
            response = client.get(payload.torrent_url)
            response.raise_for_status()
            with tempfile.NamedTemporaryFile(suffix=".torrent", delete=False) as temp_file:
                temp_file.write(response.content)
                torrent_file_path = Path(temp_file.name)
        try:
            if torrent_file_path is None:
                raise RuntimeError("failed to create temporary torrent file")
            info = lt.torrent_info(str(torrent_file_path))
            handle = torrent_session.add_torrent({"ti": info,"save_path": str(DOWNLOAD_PATH)})
            handle.set_sequential_download(True)
        finally:
            if torrent_file_path is not None:
                torrent_file_path.unlink(missing_ok=True)
    _torrent_handles[job_id] = handle

    # Wait briefly for metadata so we can expose file size/piece info to the
    # stream route right away (magnet links don't have this until libtorrent
    # fetches metadata from peers/DHT).
    meta_wait_start = time.time()
    while not handle.status().has_metadata and time.time() - meta_wait_start < 30:
        time.sleep(0.5)
    if handle.status().has_metadata:
        info = handle.torrent_file()
        update_job(
            total_size=info.total_size(),
            piece_length=info.piece_length(),
            num_pieces=info.num_pieces(),
        )

    last_reported_progress = -1
    streamable_set = False
    last_update_time = time.time()
    start_time = time.time()
    timeout = 3600
    # --- ADDED: stall detection so a dead torrent (0 peers) fails fast
    # instead of hanging silently for the full hour-long timeout. ---
    stall_timeout = 120
    last_progress_change_time = time.time()

    while True:
        status = handle.status()
        progress = round(status.progress * 100, 2)

        current_time = time.time()
        if progress != last_reported_progress or (current_time - last_update_time) > 10:
            update_job(
                progress=progress,
                state=status.state.name,
                num_peers=status.num_peers,
                num_seeds=status.num_seeds,
                download_rate=status.download_rate,
                upload_rate=status.upload_rate
            )
            log_progress(
                progress=progress,
                num_peers=status.num_peers,
                num_seeds=status.num_seeds,
                state=status.state.name,
                download_rate=status.download_rate,
            )
            last_reported_progress = progress
            last_update_time = current_time

            if not streamable_set and progress >= 12.0:
                update_job(streamable=True)
                streamable_set = True
                log_progress(status="streamable", progress=progress)

        # --- ADDED: track whether real progress is being made ---
        if progress != last_reported_progress:
            last_progress_change_time = current_time

        if progress >= 100:
            break
        # Check for timeout
        if current_time - start_time > timeout:
            raise TimeoutError(f"Torrent download timed out after {timeout} seconds")

        # --- ADDED: fail fast if there are no peers and no progress for a while ---
        if status.num_peers == 0 and (current_time - last_progress_change_time) > stall_timeout:
            raise TimeoutError(
                f"No peers found for {stall_timeout}s — torrent appears dead "
                f"(seeders reported by source: {payload.seeders})"
            )

        time.sleep(1)
    update_job(status="streamable", progress=100, streamable=True)
    log_progress(status="streamable", progress=100)

    # Download finished: persist final state to the DB (file info + completed_at).
    file_name = handle.status().name if hasattr(handle.status(), "name") else None
    file_path = str(DOWNLOAD_PATH / file_name) if file_name else str(DOWNLOAD_PATH)
    size_bytes = handle.status().total_wanted if hasattr(handle.status(), "total_wanted") else None
    _mark_completed_sync(loop, tmdb_id, file_path, file_name or "", size_bytes)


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
        job["status"] = "failed"
        job["error"] = error_message
        await save_job(job_id, job)
        async with AsyncSessionLocal() as db:
            await mark_failed(db, tmdb_id=tmdb_id, error_message=error_message)
        print(f"job {job_id}: failed - {error_message}")
    except Exception as exc:
        error_message = str(exc)
        job["status"] = "failed"
        job["error"] = error_message
        await save_job(job_id, job)
        async with AsyncSessionLocal() as db:
            await mark_failed(db, tmdb_id=tmdb_id, error_message=error_message)
        print(f"job {job_id}: failed - {error_message}")


@router.get("/torrent/health")
async def health():
    return {"status": "healthy"}


# this is for la kan desk full 
def is_movie_too_large(movie_size: str | None) -> bool:
    if not movie_size:
        return False
    s = movie_size.strip().upper()
    if s.endswith("GB"):
        needed_bytes = float(s[:-2]) * (1024 ** 3)
    elif s.endswith("MB"):
        needed_bytes = float(s[:-2]) * (1024 ** 2)
    elif s.endswith("KB"):
        needed_bytes = float(s[:-2]) * 1024
    else:
        needed_bytes = float(s)
    needed_bytes = int(needed_bytes)
    free_bytes = shutil.disk_usage(DOWNLOAD_PATH).free
    return needed_bytes > free_bytes


@router.post("/torrent/start", response_model=JobResponse)
async def start_torrent(payload: TorrentPayload, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    if not payload.magnet and not payload.torrent_url:
        raise HTTPException(status_code=400, detail="magnet or torrent_url is required")
    if payload.magnet:
        _validate_magnet(payload.magnet)
    if not payload.tmdb_id:
        raise HTTPException(status_code=400, detail="tmdb_id is required")

    tmdb_id_int = int(payload.tmdb_id)
    info_hash = _resolve_info_hash(payload)

    # Dedupe: if this movie (by tmdb_id) is already complete/streamable, don't
    # start a new download.
    existing = await get_by_tmdb_id(db, tmdb_id_int)
    if existing is not None and existing.status in ("complete", "streamable"):
        job_id = str(uuid4())
        job = {
            "job_id": job_id,
            "status": existing.status,
            "progress": 100.0,
            "streamable": existing.status == "streamable",
            "download_path": existing.file_path,
            "payload": payload.model_dump(),
        }
        await save_job(job_id, job)
        return job

    DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)
    if is_movie_too_large(payload.size):
        raise HTTPException(status_code=507, detail="not enough space in the desk (we dont have money to get more :<)")

    # --- FIXED: handle race condition with try/except IntegrityError ---
    # Insert or reuse the durable DB record for this movie (status=downloading).
    if existing is None:
        try:
            await create_downloading_record(
                db,
                tmdb_id=tmdb_id_int,
                title=payload.title,
                year=payload.year,
                info_hash=info_hash,
                source_type="magnet" if payload.magnet else "torrent_url",
                magnet_link=payload.magnet,
                torrent_url=payload.torrent_url,
            )
        except IntegrityError:
            await db.rollback()
            existing = await get_by_tmdb_id(db, tmdb_id_int)
            if existing is None:
                raise HTTPException(500, "Concurrency conflict while creating movie record")
            if existing.status in ("complete", "streamable"):
                job_id = str(uuid4())
                job = {
                    "job_id": job_id,
                    "status": existing.status,
                    "progress": 100.0,
                    "streamable": existing.status == "streamable",
                    "download_path": existing.file_path,
                    "payload": payload.model_dump(),
                }
                await save_job(job_id, job)
                return job
            raise HTTPException(
                status_code=409,
                detail=f"Movie with tmdb_id {tmdb_id_int} is already being downloaded"
            )

    job_id = str(uuid4())
    initial_job = {
        "job_id": job_id,
        "status": "queued",
        "progress": 0.0,
        "streamable": False,
        "download_path": str(DOWNLOAD_PATH),
        "payload": payload.model_dump(),
    }

    await save_job(job_id, initial_job)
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
    matching_jobs = []
    for job_id, job in _job_store.items():
        payload = job.get("payload", {})
        if payload.get("tmdb_id") == tmdb_id:
            matching_jobs.append(job)
    return matching_jobs