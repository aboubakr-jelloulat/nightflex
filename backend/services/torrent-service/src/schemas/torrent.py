from typing import Optional

from pydantic import BaseModel, ConfigDict


class TorrentCandidate(BaseModel):
	tmdb_id: str | int | None = None
	source: Optional[str] = None
	magnet: Optional[str] = None
	torrent_url: Optional[str] = None
	size: Optional[str] = None


class TorrentPayload(BaseModel):
	title: str
	magnet: Optional[str] = None
	torrent_url: Optional[str] = None
	size: Optional[str] = None
	poster: Optional[str] = None
	tmdb_id: Optional[str] = None
	year: Optional[int] = None
	source: Optional[str] = None
	torrents: Optional[list[TorrentCandidate]] = None


class StartStreamRequest(BaseModel):
	"""The browser identifies a movie; only Discovery may resolve its source."""
	model_config = ConfigDict(extra="ignore")
	tmdb_id: str | int


class JobResponse(BaseModel):
	job_id: str
	status: str
	progress: float = 0.0
	streamable: bool = False
	payload: TorrentPayload
