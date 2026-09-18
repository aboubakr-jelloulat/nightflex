import asyncio
import httpx
from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.yts import YTSSource
from src.infrastructure.external_apis.sources.pirate_bay import PirateBaySource


class TorrentSearcher:
    def __init__(self):
        self.sources = [YTSSource(), PirateBaySource()]
        self.timeout = 10.0
        self.max_connections = 10
        self.search_deadline = 5.0

    async def find_torrents_parallel(self, movies: list[dict]) -> list[Torrent]:
        movies = [movie for movie in movies if movie.get("poster_path")]

        limits = httpx.Limits(max_connections=self.max_connections, max_keepalive_connections=self.max_connections)

        async def search_one(movie: dict) -> list:
            return await asyncio.gather(
                *[source.search(client, movie.get("title"), movie.get("year"), movie.get("tmdb_id"))
                    for source in self.sources], return_exceptions=True)

        async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True, limits=limits) as client:
            tasks = [asyncio.create_task(search_one(movie)) for movie in movies]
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