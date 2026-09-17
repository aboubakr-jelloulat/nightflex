from src.infrastructure.external_apis.tmdb_client import TMDBClient
from src.infrastructure.external_apis.torrent_searcher import TorrentSearcher
from src.infrastructure.cache.decorator import cache
import re


SEARCH_CACHE_TTL_SECONDS = 300
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"
MAX_CANDIDATES_PER_PAGE = 8

class SearchMoviesHandler:

    def __init__(self):
        self.tmdb_client = TMDBClient()
        self.torrent_searcher = TorrentSearcher()

    @cache(ttl=SEARCH_CACHE_TTL_SECONDS, key_prefix="torrent-search")
    async def search(self, query: str, page: int = 1) -> dict:
        tmdb_page = await self.tmdb_client.search_movies_page(query, page)
        candidates = self._build_candidates(tmdb_page.get("results", []), query)
        torrents = await self.torrent_searcher.find_torrents_parallel(candidates)

        unique_torrents = self._best_source_per_movie(torrents)
        unique_torrents.sort(key=lambda torrent: torrent.title.casefold())

        return {
            "query": query,
            "page": tmdb_page.get("page", page),
            "per_page": len(unique_torrents),
            "total_pages": tmdb_page.get("total_pages", 1),
            "total_results": tmdb_page.get("total_results", 0),
            "available_results": len(unique_torrents),
            "results": [t.to_dict() for t in unique_torrents],
        }

    @staticmethod
    def _best_source_per_movie(torrents):
        """Keep the healthiest release when both required sources match a movie."""
        best_by_movie = {}
        for torrent in torrents:
            key = torrent.tmdb_id or torrent.title.casefold()
            current = best_by_movie.get(key)
            score = (torrent.seeders or 0, torrent.leechers or 0)
            current_score = (current.seeders or 0, current.leechers or 0) if current else (-1, -1)
            if score > current_score:
                best_by_movie[key] = torrent
        return list(best_by_movie.values())

    @staticmethod
    def _build_candidates(tmdb_results: list[dict], query: str) -> list[dict]:
        query_tokens = set(re.findall(r"[a-z0-9]+", query.casefold()))
        candidates = []
        for movie in tmdb_results:
            title = movie.get("title") or ""
            title_tokens = set(re.findall(r"[a-z0-9]+", title.casefold()))
            # TMDB search can match an overview rather than a title. The user is
            # looking for a movie title, so only fan out to external sources for
            # titles containing every requested word.
            if query_tokens and not query_tokens.issubset(title_tokens):
                continue
            release_date = movie.get("release_date")
            year = release_date.split("-")[0] if release_date else None
            tmdb_id = movie.get("id")
            candidates.append({
                "title": title,
                "year": year,
                "tmdb_id": str(tmdb_id) if tmdb_id else None,
                # TMDB has already supplied this metadata. Torrent sources
                # should only resolve an available release, not re-query TMDB.
                "poster": f"{TMDB_IMAGE_BASE}{movie['poster_path']}" if movie.get("poster_path") else None,
                "summary": movie.get("overview") or None,
                "rating": movie.get("vote_average"),
            })
            if len(candidates) == MAX_CANDIDATES_PER_PAGE:
                break
        return candidates
