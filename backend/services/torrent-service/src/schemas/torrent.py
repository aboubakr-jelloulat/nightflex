from typing import Optional

from pydantic import BaseModel


class TorrentPayload(BaseModel):
	title: str
	magnet: Optional[str] = None
	torrent_url: Optional[str] = None
	size: Optional[str] = None
	poster: Optional[str] = None
	tmdb_id: Optional[str] = None
	year: Optional[int] = None


class JobResponse(BaseModel):
	job_id: str
	status: str
	progress: float = 0.0
	streamable: bool = False
	payload: TorrentPayload