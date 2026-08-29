import httpx
from typing import Optional
from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.utils import extract_info_hash_from_url


class YTSSource:
    name = "YTS"
    DOMAIN = "yts.gg"
    QUALITY_PRIORITY = ["1080p", "720p", "480p"]
    MIN_SEEDS = 1

    async def search(self, client: httpx.AsyncClient, title: str, year: str = None, tmdb_id: str = None) -> Optional[Torrent]:
        movie = await self._search_domain(client, title, year, tmdb_id)
        if not movie:
            return None
        return self._pick_best_torrent(movie, tmdb_id)

    async def _search_domain(self, client: httpx.AsyncClient, title: str, year: str = None, tmdb_id: str = None) -> Optional[dict]:
        params = {"query_term": title}
        if year:
            params["year"] = year

        try:
            response = await client.get(f"https://{self.DOMAIN}/api/v2/list_movies.json", params=params, timeout=10.0)
            if response.status_code != 200:
                return None
            data = response.json()
        except (httpx.HTTPError, ValueError):
            return None

        if data.get("status") != "ok":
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

    def _pick_best_torrent(self, movie: dict, tmdb_id: str = None) -> Optional[Torrent]:
        torrents = movie.get("torrents") or []

        valid = [t for t in torrents if self._is_valid_torrent(t)]
        if not valid:
            return None
    
        valid.sort(key=lambda t: (-(t.get("seeds", 0)), -(t.get("peers", 0)) ))
        chosen = valid[0]

        return Torrent(
            title=movie["title"],
            source=self.name,
            info_hash=extract_info_hash_from_url(chosen["url"]),
            torrent_url=chosen["url"],
            identifier=str(movie.get("id")) if movie.get("id") is not None else None,
            size=chosen.get("size"),
            seeders=chosen.get("seeds"),
            leechers=chosen.get("peers"),
            poster=movie.get("medium_cover_image") or movie.get("large_cover_image"),
            rating=movie.get("rating"),
            year=movie.get("year"),
            summary=movie.get("summary"),
            tmdb_id=tmdb_id
        )
