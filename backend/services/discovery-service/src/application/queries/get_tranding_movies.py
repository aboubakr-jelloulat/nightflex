from src.infrastructure.external_apis.tmdb_client import TMDBClient


class GetTrendingMoviesHandler:
    def __init__(self):
        self.tmdb_client = TMDBClient()

    async def handle(self, time_window: str = "week", page: int = 1):
        return await self.tmdb_client.get_trending_movies(time_window, page)
