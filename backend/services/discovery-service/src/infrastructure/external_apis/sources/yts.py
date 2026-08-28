import httpx
import re
from src.core.entities.torrent import Torrent



#   seeder has 100% of the file and only uploads it to others.
#   leecher is still downloading the file while sharing the pieces they have. 
#   peer is a general word for any active user connected to the network swarm


class utility:

    _URL_HASH_RE = re.compile(r"([A-F0-9]{40})", re.IGNORECASE)

    @staticmethod
    def normalize_info_hash(raw: str | None) -> str | None:
        if not raw:
            return None
        return raw.strip().upper()

    @staticmethod
    def extract_info_hash_from_url(url: str | None) -> str | None:
        if not url:
            return None
        match = utility._URL_HASH_RE.search(url)
        return utility.normalize_info_hash(match.group(1)) if match else None


class YTSSource:
    name = "YTS"

    DOMAIN = "yts.gg"
    QUALITY_PRIORITY = ["1080p", "720p", "480p"]
    MIN_SEEDS = 1


    async def search(self, client: httpx.AsyncClient, title: str, year: str = None, tmdb_id: str = None) -> list[Torrent]:
        """Search YTS, return all available Torrents for the matched movie."""
        movie = await self._search_domain(client, title, year)
        if not movie:
            return []
        return self._get_all_torrents(movie, tmdb_id)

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
        # return self._match_year(movies, year)
        return movies[0] if movies else None

    # @staticmethod
    # def _match_year(movies: list[dict], year: str = None) -> dict | None:
    #     if not movies:
    #         return None
    #     if not year:
    #         return movies[0]
    #     for movie in movies:
    #         if str(movie.get("year")) == str(year):
    #             return movie
    #     return None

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

    def _get_all_torrents(self, movie: dict, tmdb_id: str = None) -> list[Torrent]:
        """Return all valid torrents for a movie."""
        torrents = movie.get("torrents") or []
        
        all_torrents = []
        for torrent_data in torrents:
            if not self._is_valid_torrent(torrent_data):
                continue
                
            torrent = Torrent(
                title=movie["title"],
                tmdb_id=tmdb_id,
                source=self.name,
                info_hash=utility.extract_info_hash_from_url(torrent_data["url"]),
                torrent_url=torrent_data["url"],
                identifier=str(movie.get("id")) if movie.get("id") is not None else None,
                size=torrent_data.get("size"),
                seeders=torrent_data.get("seeds"),
                leechers=torrent_data.get("peers"),
                poster=movie.get("medium_cover_image") or movie.get("large_cover_image"),
                rating=movie.get("rating"),
                year=movie.get("year"),
                summary=movie.get("summary")
            )
            all_torrents.append(torrent)
        
        return all_torrents
