from typing import Optional

from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.http_client import get_json


class YTSSource:
    name = "YTS"
    DOMAIN = "yts.gg"
    QUALITY_PRIORITY = ["1080p", "720p", "480p"]
    MIN_SEEDS = 10

    async def search(self, title: str, year: Optional[str] = None, tmdb_id: Optional[str] = None) -> Optional[Torrent]:

        movie = await self._search_domain(title, year)
        if not movie:
            return None
        return self._pick_best_torrent(movie, tmdb_id)

    async def _search_domain(self, title: str, year: Optional[str] = None) -> Optional[dict]:
        params = {"query_term": title, "sort_by": "seeds", "order_by": "desc"}
        if year:
            params["year"] = year

        try:
            data = await get_json(
                f"https://{self.DOMAIN}/api/v2/list_movies.json",
                params=params,
            )
        except Exception:
            return None

        if not isinstance(data, dict) or data.get("status") != "ok":
            return None

        movies = data.get("data", {}).get("movies") or []
        return movies[0] if movies else None

    def _is_valid_torrent(self, torrent: dict) -> bool:
        seeds = torrent.get("seeds", 0) or 0
        peers = torrent.get("peers", 0) or 0
        if seeds < self.MIN_SEEDS and peers < self.MIN_SEEDS:
            return False

        quality = torrent.get("quality", "")
        if quality not in self.QUALITY_PRIORITY:
            return False

        return True

    def _pick_best_torrent(self, movie: dict, tmdb_id: Optional[str] = None) -> Optional[Torrent]:

        torrents = movie.get("torrents") or []

        chosen = next((t for t in torrents if self._is_valid_torrent(t)),None) # next will return the first valid torrent or None if none are valid
        if not chosen:
            return None

        return Torrent(
            title=movie["title"],
            source=self.name,
            info_hash=chosen.get("hash"),
            torrent_url=chosen.get("url"),
            identifier=str(movie.get("id")) if movie.get("id") is not None else None,
            size=chosen.get("size"),
            seeders=chosen.get("seeds"),
            leechers=chosen.get("peers"),
            poster=movie.get("medium_cover_image") or movie.get("large_cover_image"),
            rating=movie.get("rating"),
            year=movie.get("year"),
            summary=movie.get("summary"),
            tmdb_id=tmdb_id,
        )
