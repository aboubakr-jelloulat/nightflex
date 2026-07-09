from abc import ABC, abstractmethod
from src.core.entities.torrent import Torrent

class TorrentSource(ABC):

    @abstractmethod
    async def search(self, title: str, year: str = None) -> Torrent | None:
        """Search for torrent and return torrent link"""
        pass


    @property
    @abstractmethod
    def name(self) -> str:
        pass

