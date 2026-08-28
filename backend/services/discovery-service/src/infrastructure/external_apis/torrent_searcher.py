import httpx
from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.yts import YTSSource


class TorrentSearcher:
    def __init__(self):
        self.source = YTSSource()
        self._client = httpx.AsyncClient(timeout=10.0, follow_redirects=True)


    async def find(self, title: str, year: str = None, tmdb_id: str = None) -> list[Torrent]:
        async with httpx.AsyncClient() as client:  
            results = await self.source.search(client, title, year, tmdb_id)
            return results if results else []


    async def find_torrents(self, candidates: list[dict]) -> list[Torrent]:
        if not candidates:
            return []

        all_torrents = []
        for movie in candidates:
            title = movie.get("title")
            year = movie.get("year")
            tmdb_id = movie.get("tmdb_id") 

            torrents = await self.find(title, year, tmdb_id)
            if torrents:
                all_torrents.extend(torrents)
        
        return all_torrents
