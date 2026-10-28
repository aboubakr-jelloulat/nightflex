from typing import Dict, Optional

import libtorrent as lt

_job_store: Dict[str, dict] = {}
_torrent_handles: Dict[str, lt.torrent_handle] = {}


def get_job(job_id: str) -> Optional[dict]:
	return _job_store.get(job_id)


def save_job(job_id: str, job_data: dict) -> None:
	_job_store[job_id] = job_data.copy()


def all_jobs():
	return list(_job_store.values())


def get_jobs_by_tmdb_id(tmdb_id: str) -> list[dict]:
	return [job for job in all_jobs() if job.get("payload", {}).get("tmdb_id") == tmdb_id]


def set_handle(job_id: str, handle: lt.torrent_handle) -> None:
	_torrent_handles[job_id] = handle


def get_handle(job_id: str) -> Optional[lt.torrent_handle]:
	"""Return the live libtorrent handle for a job, when it is still active."""
	return _torrent_handles.get(job_id)


def remove_handle(job_id: str) -> None:
	_torrent_handles.pop(job_id, None)
