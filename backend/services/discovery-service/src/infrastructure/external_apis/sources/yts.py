import httpx

from src.core.entities.torrent import Torrent


class YTSSource:
    name = "YTS"

    DOMAINS = ["yts.lt", "yts.ag"]
    QUALITY_PRIORITY = ["1080p", "720p", "480p"]

    async def search(self, client: httpx.AsyncClient, title: str, year: str = None) -> Torrent | None:
        """Search YTS across mirror domains, return the best matching Torrent."""
        for domain in self.DOMAINS:
            movie = await self._search_domain(client, domain, title, year)
            if movie:
                torrent = self._pick_best_torrent(movie)
                if torrent:
                    return torrent
        return None

    async def _search_domain(self, client: httpx.AsyncClient, domain: str, title: str, year: str = None) -> dict | None:
        params = {"query_term": title, "limit": 5}
        if year:
            params["year"] = year

        try:
            response = await client.get(f"https://{domain}/api/v2/list_movies.json", params=params)
            if response.status_code != 200:
                return None
            data = response.json()
        except (httpx.HTTPError, ValueError):
            return None

        if data.get("status") != "ok":
            return None

        movies = data.get("data", {}).get("movies") or []
        return self._match_year(movies, year)

    @staticmethod
    def _match_year(movies: list[dict], year: str = None) -> dict | None:
        if not movies:
            return None
        if not year:
            return movies[0]
        for movie in movies:
            if str(movie.get("year")) == str(year):
                return movie
        return None  # a year was given but nothing matched so don't guess a wrong movie

    def _pick_best_torrent(self, movie: dict) -> Torrent | None:
        """
        Picks the highest-priority available quality.
        """
        torrents = movie.get("torrents") or []
        if not torrents:
            return None

        by_quality = {t.get("quality"): t for t in torrents}
        chosen = next(
            (by_quality[q] for q in self.QUALITY_PRIORITY if q in by_quality),
            torrents[0],
        )

        return Torrent(
            title=movie["title"],
            source=self.name,
            torrent_url=chosen["url"],
            identifier=str(movie.get("id")) if movie.get("id") is not None else None,
            size=chosen.get("size"),
            seeders=chosen.get("seeds"),
            leechers=chosen.get("peers"),
            poster=movie.get("medium_cover_image") or movie.get("large_cover_image"),
            rating=movie.get("rating"),
            year=movie.get("year"),
        )