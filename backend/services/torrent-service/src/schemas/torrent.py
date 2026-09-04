from typing import Optional

from pydantic import BaseModel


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