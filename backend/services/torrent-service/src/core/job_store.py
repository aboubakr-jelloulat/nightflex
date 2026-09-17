from queue import Full, Queue
from threading import RLock
from typing import Dict, Optional

import libtorrent as lt

_job_store: Dict[str, dict] = {}
_torrent_handles: Dict[str, lt.torrent_handle] = {}
_subscribers: Dict[str, set[Queue]] = {}
_lock = RLock()


def get_job(job_id: str) -> Optional[dict]:
	with _lock:
		job = _job_store.get(job_id)
		return job.copy() if job else None


def save_job(job_id: str, job_data: dict) -> None:
	job_snapshot = job_data.copy()
	with _lock:
		_job_store[job_id] = job_snapshot
		subscribers = tuple(_subscribers.get(job_id, set()))

	for subscriber in subscribers:
		try:
			subscriber.put_nowait(job_snapshot.copy())
		except Full:
			# SSE consumers only need the newest state. A slow browser should
			# never block the torrent worker that reports progress.
			try:
				subscriber.get_nowait()
				subscriber.put_nowait(job_snapshot.copy())
			except Exception:
				continue


def all_jobs():
	with _lock:
		return [job.copy() for job in _job_store.values()]


def set_handle(job_id: str, handle: lt.torrent_handle) -> None:
	with _lock:
		_torrent_handles[job_id] = handle


def remove_handle(job_id: str) -> None:
	with _lock:
		_torrent_handles.pop(job_id, None)


def has_handle(job_id: str) -> bool:
	with _lock:
		return job_id in _torrent_handles


def subscribe(job_id: str) -> Queue:
	"""Subscribe to job snapshots without exposing the torrent payload."""
	subscriber: Queue = Queue(maxsize=16)
	with _lock:
		_subscribers.setdefault(job_id, set()).add(subscriber)
		job = _job_store.get(job_id)
	if job:
		subscriber.put_nowait(job.copy())
	return subscriber


def unsubscribe(job_id: str, subscriber: Queue) -> None:
	with _lock:
		subscribers = _subscribers.get(job_id)
		if not subscribers:
			return
		subscribers.discard(subscriber)
		if not subscribers:
			_subscribers.pop(job_id, None)
