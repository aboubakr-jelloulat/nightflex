from abc import ABC, abstractmethod

class TorrentSource(ABC):

    @abstractmethod
    async def search(self, title: str, year: str = None) -> str:
        """Search for torrent and return torrent link"""
        pass


    @property
    @abstractmethod
    def name(self) -> str:
        pass

