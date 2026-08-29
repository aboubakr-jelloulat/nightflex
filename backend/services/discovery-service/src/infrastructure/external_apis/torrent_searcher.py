import asyncio
import httpx
from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.pirate_bay import PirateBaySource
from src.infrastructure.external_apis.sources.yts import YTSSource


class TorrentSearcher:

    def __init__(self):
        self.sources = [YTSSource(), PirateBaySource()]
        self.timeout = 5.0

    async def find_torrents(self, title: str, year: str = None, tmdb_id: str = None) -> list[Torrent]:
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                results = await asyncio.gather(*[source.search(client, title, year, tmdb_id) for source in self.sources], return_exceptions=True)
            
            torrents = []
            for r in results:
                if r is not None and not isinstance(r, Exception):
                    if isinstance(r, Torrent):
                        torrents.append(r)
                    elif isinstance(r, list):
                        torrents.extend(r)
            return torrents

        except asyncio.TimeoutError:
            return []

    async def find_torrents_parallel(self, movies: list[dict]) -> list[Torrent]:
        semaphore = asyncio.Semaphore(5) 
        
        async def search_with_semaphore(movie):
            async with semaphore:
                return await self.find_torrents(movie.get("title"), movie.get("year"), movie.get("tmdb_id"))
        
        try:
            results = await asyncio.gather(*[search_with_semaphore(movie) for movie in movies], return_exceptions=True)
        except asyncio.TimeoutError:
            results = []
        
        all_torrents = []
        for group in results:
            if isinstance(group, list):
                for torrent in group:
                    all_torrents.append(torrent)
        
        return all_torrents
