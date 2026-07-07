import asyncio

from .sources.yts import YTSSource
from .sources.archive_org import ArchiveOrgSource

class TorrentSearcher:
    
    def __init__(self):
        self.sources = [
            YTSSource(),
            ArchiveOrgSource()
        ]
    
    async def find_torrent(self, title: str, year: str = None) -> dict:
        """Search sources in order (stop at first found)"""
        
        for source in self.sources:
            try:
                link = await source.search(title, year)
                if link:
                    return {
                        "found": True,
                        "source": source.name,
                        "link": link
                    }
            except Exception:
                continue
        
        return {
            "found": False,
            "source": None,
            "link": None
        }
    
    async def find_torrents_parallel(self, movies: list) -> list:
        """Find torrents for multiple movies in parallel"""
        
        tasks = []
        for movie in movies:
            title = movie.get("title")
            year = movie.get("year")
            tasks.append(self.find_torrent(title, year))
        
        return await asyncio.gather(*tasks)