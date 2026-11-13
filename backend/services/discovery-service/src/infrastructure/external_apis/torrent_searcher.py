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

    async def find_torrent(self, movie: dict) -> Torrent | None:
        """look for a torrent for movie in 2 providers (YTS, The Pirate Bay) concurrently and return the first result found"""
        try:
            results = await asyncio.wait_for(asyncio.gather(
                *(source.search(movie.get("title"), movie.get("year"), movie.get("tmdb_id"), movie.get("imdb_id")) for source in self.sources),
                return_exceptions=True,
            ), timeout=self.search_deadline)
        except asyncio.TimeoutError:
            return None

        # Preserve the configured source priority: YTS, then The Pirate Bay.
        return next((result for result in results if isinstance(result, Torrent)), None)
