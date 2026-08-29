from src.infrastructure.external_apis.tmdb_client import TMDBClient
from src.infrastructure.external_apis.torrent_searcher import TorrentSearcher

class SearchMoviesHandler:

    def __init__(self):
        self.tmdb_client = TMDBClient()
        self.torrent_searcher = TorrentSearcher()

    async def search(self, query: str, page: int = 1) -> dict:
        candidates = await self._build_candidates(query, page)
        torrents = await self.torrent_searcher.find_torrents_parallel(candidates)

        # Deduplicate torrents by tmdb_id and title
        seen_tmdb_ids = set()
        seen_titles = set()
        unique_torrents = []
        
        for torrent in torrents:
            tmdb_key = f"tmdb_{torrent.tmdb_id}" if torrent.tmdb_id else None
            title_key = f"title_{torrent.title.lower()}"
            
            is_duplicate = False
            
            if tmdb_key and tmdb_key in seen_tmdb_ids:
                is_duplicate = True
            elif title_key in seen_titles:
                is_duplicate = True
            
            if not is_duplicate:
                if tmdb_key:
                    seen_tmdb_ids.add(tmdb_key)
                seen_titles.add(title_key)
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
            print("mal9inach hahahahahhahahahaha")
            return []
        

        candidates = []
        for movie in tmdb_results:
            release_date = movie.get("release_date")
            year = release_date.split("-")[0] if release_date else None
            tmdb_id = movie.get("id")
            candidates.append({
                "title": movie["title"],
                "year": year,
                "tmdb_id": str(tmdb_id) if tmdb_id else None
            })
        return candidates
