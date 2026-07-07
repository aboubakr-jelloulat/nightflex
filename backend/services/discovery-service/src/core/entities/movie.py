
from dataclasses import dataclass
from typing import Optional, List

@dataclass
class Movie:

    tmdb_id: int
    title: str
    year: Optional[str] = None
    rating: Optional[float] = None
    poster_path: Optional[str] = None
    overview: Optional[str] = None
    genres: List[str] = None
    has_torrent: bool = False
    torrent_source: Optional[str] = None
    torrent_link: Optional[str] = None
    
    def to_dict(self):
        return {
            "id": self.tmdb_id,
            "title": self.title,
            "year": self.year,
            "rating": self.rating,
            "poster_path": self.poster_path,
            "overview": self.overview,
            "genres": self.genres or [],
            "has_torrent": self.has_torrent,
            "torrent_source": self.torrent_source,
            "torrent_link": self.torrent_link
        }
    
