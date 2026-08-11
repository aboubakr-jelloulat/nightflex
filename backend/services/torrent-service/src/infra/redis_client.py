import json
import os
from typing import Any, Optional

import redis.asyncio as redis

_redis_client: Optional[redis.Redis] = None

def get_redis_client() -> redis.Redis:
	global _redis_client
	if _redis_client is None:
		redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
		_redis_client = redis.from_url(redis_url, decode_responses=True)
	return _redis_client

def torrent_job_key(job_id:str) ->str:
	return f"torrent_job:{job_id}"

async def save_job(job_id: str, job_data: dict[str, Any]) -> None:
	client = get_redis_client()
	await client.set(torrent_job_key(job_id), json.dumps(job_data))
	await client.expire(torrent_job_key(job_id), 60 * 60 * 24)


async def get_job(job_id: str) -> dict[str, Any] | None:
	client = get_redis_client()
	raw = await client.get(torrent_job_key(job_id))
	if not raw:
		return None
	return json.loads(raw)


async def delete_job(job_id: str) -> None:
	client = get_redis_client()
	await client.delete(torrent_job_key(job_id))