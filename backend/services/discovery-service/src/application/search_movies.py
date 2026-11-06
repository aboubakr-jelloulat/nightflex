from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.tmdb_client import TMDBClient
from src.infrastructure.external_apis.torrent_searcher import TorrentSearcher
from src.infrastructure.cache.decorator import cache


SEARCH_CACHE_TTL_SECONDS = 3600 # 1 hour

class SearchMoviesHandler:

    def __init__(self):
        self.tmdb_client = TMDBClient()
        self.torrent_searcher = TorrentSearcher()

    @cache(ttl=SEARCH_CACHE_TTL_SECONDS, key_prefix="movie-search")
    async def search(self, query: str, page: int = 1) -> dict:
        movies = await self._build_candidates(query, page)
        if not movies:
            return {
                "query": query,
                "page": page,
                "total_results": 0,
                "results": [],
            }

        return {
            "query": query,
            "page": page,
            "total_results": len(movies),
            "results": movies,
        }

    async def resolve_torrent_source(self, tmdb_id: int) -> dict | None:
        """Find a playable source only after a user explicitly starts playback."""
        movie = await self.tmdb_client.get_movie(tmdb_id)
        if not isinstance(movie, dict) or not isinstance(movie.get("title"), str):
            return None
        imdb_id = movie.get("imdb_id")
        if not isinstance(imdb_id, str) or not imdb_id.startswith("tt") or not imdb_id[2:].isdigit():
            return None

        release_date = movie.get("release_date")
        year = release_date[:4] if isinstance(release_date, str) else None
        torrent = await self.torrent_searcher.find_torrent({
            "title": movie["title"],
            "tmdb_id": str(tmdb_id),
            "year": year,
            "imdb_id": imdb_id,
        })
        if not torrent or (not torrent.magnet and not torrent.torrent_url):
            return None
        return self._torrent_payload(movie, torrent, tmdb_id, year)

    @staticmethod
    def _torrent_payload(movie: dict, torrent: Torrent, tmdb_id: int, year: str | None) -> dict:
        poster_path = movie.get("poster_path")
        return {
            "title": movie["title"],
            "tmdb_id": str(tmdb_id),
            "year": int(year) if year and year.isdigit() else None,
            "poster": f"https://image.tmdb.org/t/p/w500{poster_path}" if isinstance(poster_path, str) else None,
            "source": torrent.source,
            "magnet": torrent.magnet,
            "torrent_url": torrent.torrent_url,
            "size": torrent.size,
        }

    async def _build_candidates(self, query: str, page: int) -> list[dict]:
        tmdb_results = await self.tmdb_client.search_movies(query, page)
        if not tmdb_results:
            return []

        candidates = []
        for movie in tmdb_results:
            poster_path = movie.get("poster_path")
            if not poster_path:
                continue

            release_date = movie.get("release_date")
            year = release_date.split("-")[0] if release_date else None
            tmdb_id = movie.get("id")

            candidates.append({
                "title": movie["title"],
                "year": year,
                "tmdb_id": str(tmdb_id) if tmdb_id else None,
                "poster": f"https://image.tmdb.org/t/p/w500{poster_path}",
                "rating": movie.get("vote_average"),
                "summary": movie.get("overview"),
            })

        return candidates
