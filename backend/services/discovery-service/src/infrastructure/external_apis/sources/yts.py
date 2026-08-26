import httpx
from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.utils import extract_info_hash_from_url


#   seeder has 100% of the file and only uploads it to others.
#   leecher is still downloading the file while sharing the pieces they have. 
#   peer is a general word for any active user connected to the network swarm

class YTSSource:
    name = "YTS"

    DOMAIN = "yts.gg"
    QUALITY_PRIORITY = ["1080p", "720p", "480p"]
    MIN_SEEDS = 1


    async def search(self, client: httpx.AsyncClient, title: str, year: str = None) -> Torrent | None:
        """Search YTS, return the best available Torrent for the matched movie."""
        movie = await self._search_domain(client, title, year)
        if not movie:
            return None
        return self._pick_best_torrent(movie)

    async def _search_domain(self, client: httpx.AsyncClient, title: str, year: str = None) -> dict | None:
        params = {"query_term": title}
        if year:
            params["year"] = year

        try:
            response = await client.get(f"https://{self.DOMAIN}/api/v2/list_movies.json", params=params)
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
        return None

    def _is_valid_torrent(self, torrent: dict) -> bool:
        """Reject dead torrents and anything that isn't a real movie file torrent."""
        seeds = torrent.get("seeds", 0) or 0
        peers = torrent.get("peers", 0) or 0
        if seeds < self.MIN_SEEDS and peers < self.MIN_SEEDS:
            return False  # dead torrent, no source to download from

        quality = torrent.get("quality", "")
        if quality not in self.QUALITY_PRIORITY:
            return False

        return True

    def _pick_best_torrent(self, movie: dict) -> Torrent | None:
        torrents = movie.get("torrents") or []

        valid = [t for t in torrents if self._is_valid_torrent(t)]
        if not valid:
            return None

        def score(t):
            seeds = t.get("seeds", 0) or 0
            peers = t.get("peers", 0) or 0
            try:
                q_rank = self.QUALITY_PRIORITY.index(t.get("quality"))
            except ValueError:
                q_rank = len(self.QUALITY_PRIORITY)
            return (seeds, peers, -q_rank)
    
        # higher seeds first, then peers, then better quality 
        chosen = max(valid, key=score)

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
        )