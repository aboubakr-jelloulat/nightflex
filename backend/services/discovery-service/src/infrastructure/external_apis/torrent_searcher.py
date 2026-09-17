import asyncio
import httpx
from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.yts import YTSSource
from src.infrastructure.external_apis.sources.pirate_bay import PirateBaySource


class TorrentSearcher:
    def __init__(self):
        self.sources = [YTSSource(), PirateBaySource()]
        self.timeout = 10.0
        self.max_concurrent_candidates = 10
        self.search_deadline = 4.0

    async def find_torrents(self, title: str, year: str = None, tmdb_id: str = None) -> list[Torrent]:
        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
            results = await asyncio.gather(
                *[source.search(client, title, year, tmdb_id) for source in self.sources], return_exceptions=True)
        
        torrents = []
        for r in results:
            if r is None:
               continue
            if isinstance(r, Torrent):
                torrents.append(r)
            elif isinstance(r, list):
                torrents.extend(r)
        return torrents

    async def find_torrents_parallel(self, movies: list[dict]) -> list[Torrent]:
        movies = [movie for movie in movies if movie.get("poster_path")]
        semaphore = asyncio.Semaphore(self.max_concurrent_candidates)
        limits = httpx.Limits(
            max_connections=self.max_concurrent_candidates * len(self.sources),
            max_keepalive_connections=self.max_concurrent_candidates * len(self.sources),
        )
        
        async def search_with_semaphore(movie):
            async with semaphore:
                return await asyncio.gather(
                    *[source.search(client, movie.get("title"), movie.get("year"), movie.get("tmdb_id"))
                      for source in self.sources],
                    return_exceptions=True,
                )
        
        async with httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=True,
            limits=limits,
            headers={"User-Agent": "Nightflex/1.0 (+https://nightflex.local)"},
        ) as client:
            tasks = [asyncio.create_task(search_with_semaphore(movie)) for movie in movies]
            done, pending = await asyncio.wait(tasks, timeout=self.search_deadline)
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)

        all_torrents = []
        for task in done:
            if task.cancelled():
                continue
            try:
                group = task.result()
            except Exception:
                continue
            if isinstance(group, list):
                for torrent in group:
                    if isinstance(torrent, Torrent):
                        all_torrents.append(torrent)
                    elif isinstance(torrent, list):
                        all_torrents.extend(torrent)
        
        return all_torrents
