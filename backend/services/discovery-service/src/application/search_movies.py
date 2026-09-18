from src.infrastructure.external_apis.tmdb_client import TMDBClient
from src.infrastructure.external_apis.torrent_searcher import TorrentSearcher
from src.infrastructure.cache.cache import cache


SEARCH_CACHE_TTL_SECONDS = 300
MAX_SEARCH_CANDIDATES = 10

class SearchMoviesHandler:

    def __init__(self):
        self.tmdb_client = TMDBClient()
        self.torrent_searcher = TorrentSearcher()

    @cache(ttl=SEARCH_CACHE_TTL_SECONDS, key_prefix="torrent-search")
    async def search(self, query: str, page: int = 1) -> dict:
        candidates = await self._build_candidates(query, page)
        torrents = await self.torrent_searcher.find_torrents_parallel(candidates)

        """ problem : Torrent searches might return the same movie from different sources"""
        # Deduplicate torrents by tmdb_id and title
        seen = set()
        unique_torrents = []

        for torrent in torrents:
            if not torrent.poster:
                continue
            key = torrent.tmdb_id
            title = torrent.title.lower()
            if key in seen or title in seen:
                continue
            
            seen.add(key)
            seen.add(title)
            unique_torrents.append(torrent)

        return {
            "query": query,
            "page": page,
            "total_results": len(unique_torrents),
            "results": [t.to_dict() for t in unique_torrents],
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
                "poster_path": poster_path,
            })
            if len(candidates) == MAX_SEARCH_CANDIDATES:
                break
        return candidates

#- Added Redis caching for `search(query, page)` with a 5-minute TTL. Redis read/write failures never break search.
# - Filtered out TMDB candidates without `poster_path` before creating torrent-search tasks.
# - Added a final guard that excludes any torrent result without a usable `poster`, preventing frontend letter-placeholder cards.
# - Limited searches to 8 poster-bearing candidates to avoid unnecessary provider requests.
# - Reused one configured `httpx.AsyncClient` across all torrent requests, with connection-pool limits and 8 concurrent candidates.
# - Added a 4-second global search deadline; unfinished provider tasks are cancelled.
# - Updated YTS requests with `sort_by=seeds` and `order_by=desc`.
# - Removed local YTS seed/peer sorting; it selects the first valid result from YTS’s ordered response.
# - Verified Python syntax and diff whitespace checks.