import httpx
from .base import TorrentSource

class YTSSource(TorrentSource):
    
    @property
    def name(self) -> str:
        return "YTS"
    
    def __init__(self):
        self.domains = ["yts.lt", "yts.ag"]   # "yts.rs"
        self.quality_order = ["1080p", "720p", "480p"]
        self.timeout = 10.0
    
    async def search(self, title: str, year: str = None) -> str:
        """Search YTS API and return magnet link"""
        
        for domain in self.domains:
            result = await self._try_domain(domain, title, year)
            if result:
                return result
        
        return None
    
    async def _try_domain(self, domain: str, title: str, year: str = None) -> str:
        
        url = f"https://{domain}/api/v2/list_movies.json"
        params = {"query_term": title, "limit": 5}
        if year:
            params["year"] = year
        
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=True) as client:
                response = await client.get(url, params=params)
                
                if response.status_code != 200:
                    return None
                
                data = response.json()
                
                if data.get("status") != "ok":
                    return None
                
                movies = data.get("data", {}).get("movies", [])
                
                return self._find_best_torrent(movies, year)
                
        except Exception:
            return None
    
    def _find_best_torrent(self, movies: list, year: str = None) -> str:
        """Find the best quality torrent from movie list"""
        
        for movie in movies:
            if year and str(movie.get("year")) != str(year):
                continue
            
            torrents = movie.get("torrents", [])
            
            for quality in self.quality_order:
                for torrent in torrents:
                    if torrent.get("quality") == quality:
                        # print(f"[YTS] Selected match: {movie.get('title')} ({movie.get('year')}) " f"[{quality}] -> {movie.get('url')}")  ##############
                        return torrent.get("url")
            
            if torrents:
                return torrents[0].get("url")
        
        return None