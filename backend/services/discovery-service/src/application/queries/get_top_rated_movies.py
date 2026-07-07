from src.infrastructure.external_apis.tmdb_client import TMDBClient

class GetTopRatedMoviesHandler:
    def __init__(self):
        self.tmdb_client = TMDBClient()

    async def handle(self, page: int = 1):
        return await self.tmdb_client.get_top_rated_movies(page)
