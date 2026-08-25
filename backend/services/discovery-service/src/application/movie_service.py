from src.infrastructure.external_apis.tmdb_client import TMDBClient


class MovieHandler:
    def __init__(self):
        self.tmdb_client = TMDBClient()
        
    async def popular(self, page: int = 1):
        return await self.tmdb_client.get_popular_movies(page)

    async def top_rated(self, page: int = 1):
        return await self.tmdb_client.get_top_rated_movies(page)

    async def latest(self):
        return await self.tmdb_client.get_latest_movie()

    async def trending(self, time_window: str = "week", page: int = 1):
        return await self.tmdb_client.get_trending_movies(time_window, page)
