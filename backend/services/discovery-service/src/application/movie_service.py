from src.infrastructure.external_apis.tmdb_client import TMDBClient


_TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"


def attach_image_urls(movie: dict) -> dict:
    """Adds full poster URLs to a raw TMDB movie dict without mutating the original."""
    movie = dict(movie) 
    poster_path = movie.get("poster_path")
    movie["poster_url"] = f"{_TMDB_IMAGE_BASE}{poster_path}" if poster_path else None

    return movie


def attach_image_urls_many(movies: list[dict]) -> list[dict]:
    return [attach_image_urls(m) for m in movies]


class MovieHandler:
    def __init__(self):
        self.tmdb_client = TMDBClient()

    async def popular(self, page: int = 1):
        results = await self.tmdb_client.get_popular_movies(page)
        return attach_image_urls_many(results)

    async def top_rated(self, page: int = 1):
        results = await self.tmdb_client.get_top_rated_movies(page)
        return attach_image_urls_many(results)

    async def latest(self):
        result = await self.tmdb_client.get_latest_movie()
        return attach_image_urls(result) if result else result

    async def trending(self, time_window: str = "week", page: int = 1):
        results = await self.tmdb_client.get_trending_movies(time_window, page)
        return attach_image_urls_many(results)
    
