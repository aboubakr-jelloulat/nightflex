from typing import Optional
from src.infrastructure.external_apis.tmdb_client import TMDBClient

class DiscoverMoviesHandler:
    def __init__(self):
        self.tmdb_client = TMDBClient()

    async def handle(self, genre: Optional[int] = None, year: Optional[int] = None, 
                    min_rating: Optional[float] = None, sort_by: str = "popularity.desc", page: int = 1):
        
        return await self.tmdb_client.discover_movies(genre, year, min_rating, sort_by, page)
