from typing import Optional

from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.http_client import get_json


class YTSSource:
    name = "YTS"
    DOMAIN = "yts.gg"
    QUALITY_PRIORITY = ["1080p", "720p", "480p"]
    MIN_SEEDS = 10

    async def search(self, title: str, year: Optional[str] = None, tmdb_id: Optional[str] = None,
        imdb_id: Optional[str] = None) -> Optional[Torrent]:
        movie = await self._search_domain(imdb_id)
        if not movie:
            return None
        return self._pick_best_torrent(movie, tmdb_id)

    async def _search_domain(self, imdb_id: Optional[str]) -> Optional[dict]:
        if not isinstance(imdb_id, str) or not imdb_id.startswith("tt") or not imdb_id[2:].isdigit():
            return None
        params = {"query_term": imdb_id, "sort_by": "seeds", "order_by": "desc"}

        try:
            data = await get_json(
                f"https://{self.DOMAIN}/api/v2/list_movies.json",
                params=params,
            )
        except Exception:
            return None

        if not isinstance(data, dict) or data.get("status") != "ok":
            return None

        result_data = data.get("data")
        movies = result_data.get("movies") if isinstance(result_data, dict) else []
        return next((movie for movie in movies if isinstance(movie, dict) and movie.get("imdb_code") == imdb_id), None) if isinstance(movies, list) else None

    def _is_valid_torrent(self, torrent: dict) -> bool:
        if not isinstance(torrent, dict):
            return False
        try:
            seeds, peers = int(torrent.get("seeds", 0) or 0), int(torrent.get("peers", 0) or 0)
        except (TypeError, ValueError):
            return False
        if seeds < self.MIN_SEEDS and peers < self.MIN_SEEDS:
            return False

        quality = torrent.get("quality", "")
        if quality not in self.QUALITY_PRIORITY:
            return False

        return True

    def _pick_best_torrent(self, movie: dict, tmdb_id: Optional[str] = None) -> Optional[Torrent]:

        if not isinstance(movie, dict):
            return None
        torrents = movie.get("torrents") or []

        chosen = next((t for t in torrents if self._is_valid_torrent(t)),None) # next will return the first valid torrent or None if none are valid
        if not chosen:
            return None
        torrent_url = chosen.get("url")
        if not isinstance(movie.get("title"), str) or not isinstance(torrent_url, str) or not torrent_url.startswith("https://"):
            return None

        return Torrent(
            title=movie["title"],
            source=self.name,
            info_hash=chosen.get("hash"),
            torrent_url=torrent_url,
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
