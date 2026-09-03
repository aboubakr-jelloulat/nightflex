from dataclasses import dataclass
from typing import Optional


@dataclass
class Torrent:
    title: str
    source: str

    tmdb_id: Optional[str] = None
    
    tmdb_id: Optional[str] = None
    
    info_hash: Optional[str] = None

    torrent_url: Optional[str] = None
    magnet: Optional[str] = None

    identifier: Optional[str] = None

    size: Optional[str] = None
    seeders: Optional[int] = None
    leechers: Optional[int] = None

    poster: Optional[str] = None
    rating: Optional[float] = None
    year: Optional[int] = None
    summary: Optional[str] = None

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v is not None}