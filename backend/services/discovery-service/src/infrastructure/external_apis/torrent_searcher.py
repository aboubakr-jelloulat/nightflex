import asyncio
import logging

import httpx

from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.archive_org import ArchiveOrgSource
from src.infrastructure.external_apis.sources.yts import YTSSource

logger = logging.getLogger(__name__)


class TorrentSearcher:

    def __init__(self):
        self.sources = [YTSSource(), ArchiveOrgSource()]
        self._client = httpx.AsyncClient(timeout=10.0, follow_redirects=True)

    async def close(self):
        await self._client.aclose()

    async def find_torrent(self, title: str, year: str = None) -> Torrent | None:
        """Query every source for one movie, return the best available match."""
        results = await asyncio.gather(
            *(self._safe_search(source, title, year) for source in self.sources)
        )
        # `results` keeps self.sources order, so the first non-None entry
        # is automatically the most-preferred source that found something.
        return next((r for r in results if r is not None), None)

    async def _safe_search(self, source, title: str, year: str = None) -> Torrent | None:
        try:
            return await source.search(self._client, title, year)
        except Exception:
            logger.warning("%s search failed for %r", source.name, title, exc_info=True)
            return None

    async def find_torrents_parallel(self, movies: list[dict]) -> list[Torrent]:
        """Find torrents for multiple movies in parallel. Misses are simply omitted."""
        tasks = [self.find_torrent(m.get("title"), m.get("year")) for m in movies]
        results = await asyncio.gather(*tasks)
        return [r for r in results if r is not None]