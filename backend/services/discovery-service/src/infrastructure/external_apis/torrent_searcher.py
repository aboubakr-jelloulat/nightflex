import asyncio
import httpx
from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.pirate_bay import PirateBaySource
from src.infrastructure.external_apis.sources.yts import YTSSource


class TorrentSearcher:

    def __init__(self):
        self.sources = [YTSSource(), PirateBaySource()]
        self._client = httpx.AsyncClient(timeout=10.0, follow_redirects=True)

    async def close(self):
        await self._client.aclose()

    async def find_torrents(self, title: str, year: str = None) -> list[Torrent]:
        results = await asyncio.gather(*[source.search(self._client, title, year) for source in self.sources], return_exceptions=True)
        
        return [r for r in results if r is not None and not isinstance(r, Exception)]


    async def find_torrents_parallel(self, movies: list[dict]) -> list[Torrent]:
        tasks = [self.find_torrents(m.get("title"), m.get("year")) for m in movies]
        results = await asyncio.gather(*tasks)

        return [torrent for group in results for torrent in group]
    
