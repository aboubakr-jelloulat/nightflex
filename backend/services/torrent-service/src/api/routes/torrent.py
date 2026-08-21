import asyncio
import os
import re
import tempfile
import shutil
import time
import sqlite3
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from typing import Optional, Dict, List
from uuid import uuid4
import httpx
import libtorrent as lt
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

# Database setup
DATABASE_FILE = '/tmp/nightflex/jobs.db'

def init_db():
    """Initialize the database and create tables if they don't exist."""
    # Ensure the directory exists
    os.makedirs(os.path.dirname(DATABASE_FILE), exist_ok=True)
    conn = sqlite3.connect(DATABASE_FILE)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            title TEXT,
            tmdb_id TEXT,
            status TEXT,
            progress REAL,
            streamable BOOLEAN,
            download_path TEXT,
            payload_json TEXT
        )
    ''')
    conn.commit()
    conn.close()

# Initialize database on module load
init_db()

def get_db_connection():
    """Get a database connection with row factory set to sqlite3.Row."""
    conn = sqlite3.connect(DATABASE_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def get_job(job_id: str) -> Optional[dict]:
    """Get job from database by job_id."""
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM jobs WHERE job_id = ?', (job_id,))
    row = c.fetchone()
    conn.close()
    if row:
        job = dict(row)
        job['payload'] = json.loads(job['payload_json'])
        return job
    return None

def save_job(job_id: str, job_data: dict) -> None:
    """Save job to database (blocking operation)."""
    conn = get_db_connection()
    c = conn.cursor()
    # Prepare data for insertion/update
    payload_json = json.dumps(job_data.get('payload', {}))
    c.execute('''
        INSERT OR REPLACE INTO jobs 
        (job_id, title, tmdb_id, status, progress, streamable, download_path, payload_json)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        job_id,
        job_data.get('title'),
        job_data.get('tmdb_id'),
        job_data.get('status'),
        job_data.get('progress', 0.0),
        job_data.get('streamable', False),
        job_data.get('download_path'),
        payload_json
    ))
    conn.commit()
    conn.close()

def get_jobs_by_tmdb_id(tmdb_id: str) -> List[dict]:
    """Get all jobs with a given tmdb_id from the database."""
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM jobs WHERE tmdb_id = ?', (tmdb_id,))
    rows = c.fetchall()
    conn.close()
    jobs = []
    for row in rows:
        job = dict(row)
        job['payload'] = json.loads(job['payload_json'])
        jobs.append(job)
    return jobs

# Async wrappers to run database operations in a thread pool
async def get_job_async(job_id: str) -> Optional[dict]:
    """Async wrapper for get_job."""
    return await asyncio.to_thread(get_job, job_id)

async def save_job_async(job_id: str, job_data: dict) -> None:
    """Async wrapper for save_job."""
    await asyncio.to_thread(save_job, job_id, job_data)

async def get_jobs_by_tmdb_id_async(tmdb_id: str) -> List[dict]:
    """Async wrapper for get_jobs_by_tmdb_id."""
    return await asyncio.to_thread(get_jobs_by_tmdb_id, tmdb_id)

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

class JobResponse(BaseModel):
    job_id: str
    status: str
    progress: float = 0.0
    streamable: bool = False
    payload: TorrentPayload

# In-memory job store (kept for backward compatibility during transition, but not used for persistence)
_job_store: Dict[str, dict] = {}

def get_job_from_memory(job_id: str) -> Optional[dict]:
    """Get job from in-memory store (legacy)."""
    return _job_store.get(job_id)

async def save_job_to_memory(job_id: str, job_data: dict) -> None:
    """Save job to in-memory store (legacy)."""
    _job_store[job_id] = job_data.copy()

router = APIRouter()
DOWNLOAD_PATH = Path(os.getenv("DOWNLOAD_PATH", "/tmp/nightflex/movies"))
DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)

_BTIH_HEX_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_BTIH_BASE32_RE = re.compile(r"^[A-Z2-7]{32}$")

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

def _persist_job(loop: asyncio.AbstractEventLoop, job_id: str, job: dict, **updates) -> None:
    """Update job in both memory and database."""
    job.update(updates)
    # Update in-memory store (for backward compatibility)
    _job_store[job_id] = job.copy()
    # Save to database in the event loop thread (since we are called from a thread, we run the async save in the loop)
    future = asyncio.run_coroutine_threadsafe(save_job_async(job_id, job.copy()), loop)
    future.result()

def _download_torrent_sync(loop: asyncio.AbstractEventLoop, job_id: str, payload: TorrentPayload, job: dict) -> None:
    last_logged_status = None
    last_logged_progress = None

    def update_job(**updates) -> None:
        _persist_job(loop, job_id, job, **updates)

    def log_progress(status: str | None = None, progress: int | None = None, **kwargs) -> None:
        nonlocal last_logged_status, last_logged_progress
        if status is not None and status != last_logged_status:
            print(f"job {job_id}: status {status}")
            last_logged_status = status
        if progress is not None and progress != last_logged_progress:
            print(f"job {job_id}: progress {progress}%")
            last_logged_progress = progress

    update_job(status="downloading", progress=0, streamable=False)
    log_progress(status="downloading", progress=0)
    DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)

    session = lt.session()
    session.listen_on(6881, 6891)

    if payload.magnet:
        handle = lt.add_magnet_uri(session, payload.magnet, {"save_path": str(DOWNLOAD_PATH)})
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
            handle = session.add_torrent({"ti": info, "save_path": str(DOWNLOAD_PATH)})
            handle.set_sequential_download(True)
        finally:
            if torrent_file_path is not None:
                torrent_file_path.unlink(missing_ok=True)

    last_reported_progress = -1
    streamable_set = False
    last_update_time = time.time()
    start_time = time.time()
    timeout = 3600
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
            log_progress(progress=progress)
            last_reported_progress = progress
            last_update_time = current_time

            if not streamable_set and progress >= 12.0:
                update_job(streamable=True)
                streamable_set = True
                log_progress(status="streamable", progress=progress)

        if progress >= 100:
            break
        # Check for timeout
        if current_time - start_time > timeout:
            raise TimeoutError(f"Torrent download timed out after {timeout} seconds")

        time.sleep(1)
    update_job(status="streamable", progress=100, streamable=True)
    log_progress(status="streamable", progress=100)

async def run_download(job_id: str, payload: TorrentPayload):
    job = await get_job_async(job_id)
    if not job:
        job = get_job_from_memory(job_id)
        if not job:
            return
    try:
        loop = asyncio.get_running_loop()
        await asyncio.to_thread(_download_torrent_sync, loop, job_id, payload, job)
        print(f"job {job_id}: finished")
    except httpx.HTTPStatusError as exc:
        job["status"] = "failed"
        job["error"] = f"torrent_url returned HTTP {exc.response.status_code}: {exc.request.url}"
        await save_job_async(job_id, job)
        print(f"job {job_id}: failed - {job['error']}")
    except Exception as exc:
        job["status"] = "failed"
        job["error"] = str(exc)
        await save_job_async(job_id, job)
        print(f"job {job_id}: failed - {job['error']}")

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
async def start_torrent(payload: TorrentPayload, background_tasks: BackgroundTasks):
    if not payload.magnet and not payload.torrent_url:
        raise HTTPException(status_code=400, detail="magnet or torrent_url is required")
    if payload.magnet:
        _validate_magnet(payload.magnet)
    DOWNLOAD_PATH.mkdir(parents=True, exist_ok=True)
    if is_movie_too_large(payload.size):
        raise HTTPException(status_code=507, detail="not enough space in the desk (we dont have money to get more :<)")
    job_id = str(uuid4())
    initial_job = {
        "job_id": job_id,
        "title": payload.title,
        "tmdb_id": payload.tmdb_id,
        "status": "queued",
        "progress": 0.0,
        "streamable": False,
        "download_path": str(DOWNLOAD_PATH),
        "payload": payload.model_dump(),
    }
    await save_job_async(job_id, initial_job)
    background_tasks.add_task(run_download, job_id, payload)
    return initial_job

@router.get("/torrent/jobs/{job_id}")
async def get_job_endpoint(job_id: str):
    job = await get_job_async(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")
    return job

@router.get("/torrent/jobs/tmdb/{tmdb_id}")
async def get_jobs_by_tmdb_id_endpoint(tmdb_id: str):
    jobs = await get_jobs_by_tmdb_id_async(tmdb_id)
    return jobs
