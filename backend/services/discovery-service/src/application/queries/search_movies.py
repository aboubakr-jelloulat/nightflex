from src.infrastructure.external_apis.tmdb_client import TMDBClient
from src.infrastructure.external_apis.torrent_searcher import TorrentSearcher


class SearchMoviesHandler:
    """
    TMDB is used ONLY to build good search terms (title year)  its
    metadata never reaches the response. Everything returned to the
    client comes from the `Torrent` that was actually found, so the
    frontend never shows a poster/rating for something that doesn't
    have a real match behind it.
    """

    MAX_TORRENT_SEARCHES = 15

    def __init__(self):
        self.tmdb_client = TMDBClient()
        self.torrent_searcher = TorrentSearcher()

    async def handle(self, query: str, page: int = 1) -> dict:
        candidates = await self._build_candidates(query, page)
        torrents = await self.torrent_searcher.find_torrents_parallel(candidates)

        return {
            "query": query,
            "page": page,
            "total_results": len(torrents),
            "results": [t.to_dict() for t in torrents],
        }

    async def _build_candidates(self, query: str, page: int) -> list[dict]:
        """Build the (title, year) search terms to try against the torrent sources."""
        tmdb_results = await self.tmdb_client.search_movies(query, page)

        if not tmdb_results:
            # TMDB found nothing still worth trying the raw query directly.
            return [{"title": query, "year": None}]

        candidates = []
        for movie in tmdb_results[: self.MAX_TORRENT_SEARCHES]:
            release_date = movie.get("release_date")
            year = release_date.split("-")[0] if release_date else None
            candidates.append({"title": movie["title"], "year": year})
        return candidates
