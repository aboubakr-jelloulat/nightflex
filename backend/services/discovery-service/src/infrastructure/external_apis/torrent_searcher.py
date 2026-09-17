import asyncio
import httpx
from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.yts import YTSSource
from src.infrastructure.external_apis.sources.pirate_bay import PirateBaySource


class TorrentSearcher:
    def __init__(self):
        self.sources = [YTSSource(), PirateBaySource()]
        self.timeout = httpx.Timeout(connect=2.0, read=4.0, write=2.0, pool=2.0)
        self.search_deadline = 5.0
        self.max_concurrent_candidates = 8

    async def _find_torrents(self, client: httpx.AsyncClient, candidate: dict) -> list[Torrent]:
        results = await asyncio.gather(
            *[
                source.search(client, candidate.get("title"), candidate.get("year"), candidate.get("tmdb_id"))
                for source in self.sources
            ],
            return_exceptions=True,
        )

        torrents: list[Torrent] = []
        for result in results:
            if isinstance(result, Torrent):
                # Display the canonical TMDB name, not an untrusted release name
                # returned by an external index.
                result.title = candidate.get("title") or result.title
                result.tmdb_id = candidate.get("tmdb_id")
                result.poster = candidate.get("poster") or result.poster
                result.summary = candidate.get("summary") or result.summary
                result.rating = candidate.get("rating") if candidate.get("rating") is not None else result.rating
                result.year = candidate.get("year") or result.year
                torrents.append(result)
        return torrents

    async def find_torrents_parallel(self, movies: list[dict]) -> list[Torrent]:
        if not movies:
            return []

        semaphore = asyncio.Semaphore(self.max_concurrent_candidates)

        async def search_with_semaphore(movie: dict):
            async with semaphore:
                return await self._find_torrents(client, movie)

        limits = httpx.Limits(
            max_connections=self.max_concurrent_candidates * len(self.sources),
            max_keepalive_connections=self.max_concurrent_candidates * len(self.sources),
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

        all_torrents: list[Torrent] = []
        for task in done:
            try:
                group = task.result()
            except Exception:
                continue
            if isinstance(group, list):
                all_torrents.extend(group)
        return all_torrents
