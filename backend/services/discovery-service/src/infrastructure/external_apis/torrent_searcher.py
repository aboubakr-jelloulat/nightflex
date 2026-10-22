import asyncio
import logging

from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.yts import YTSSource
from src.infrastructure.external_apis.sources.pirate_bay import PirateBaySource


logger = logging.getLogger(__name__)


class TorrentSearcher:
    def __init__(self):
        self.sources = [YTSSource(), PirateBaySource()]
        self.search_deadline = 5.0

    async def find_torrents_parallel(self, movies: list[dict]) -> list[Torrent]:
        async def search_one(movie: dict) -> list:
            return await asyncio.gather(
                *[
                    source.search(
                        movie.get("title"),
                        movie.get("year"),
                        movie.get("tmdb_id"),
                    )
                    for source in self.sources
                ],
                return_exceptions=True,
            )

        tasks = [asyncio.create_task(search_one(movie)) for movie in movies]
        done, pending = await asyncio.wait(tasks, timeout=self.search_deadline)
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)

        all_torrents = []
        # Keep TMDB candidate order and YTS-before-Pirate-Bay source order stable.
        for task in tasks:
            if task not in done:
                continue
            if task.cancelled():
                continue
            if task.exception() is not None:
                continue
            group = task.result()
            if isinstance(group, list):
                for torrent in group:
                    if isinstance(torrent, Torrent):
                        all_torrents.append(torrent)
                    elif isinstance(torrent, list):
                        all_torrents.extend(torrent)

        return all_torrents
