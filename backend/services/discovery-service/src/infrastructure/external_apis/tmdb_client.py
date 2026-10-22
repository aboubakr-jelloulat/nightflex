from dotenv import load_dotenv

from src.core.secrets import get_secret
from src.infrastructure.external_apis.http_client import get_json
from src.infrastructure.cache.decorator import cache


load_dotenv()

CACHE_TTL_POPULAR: int = 3600 * 2 # 2 h
CACHE_TTL_TOP_RATED: int = 3600 * 2 # 2 h
CACHE_TTL_LATEST: int = 3600 # 1 h
CACHE_TTL_TRENDING: int = 3600 * 2 # 2 h

class TMDBClient:
    def __init__(self):
        self.access_token = get_secret("TMDB_ACCESS_TOKEN")
        self.base_url = "https://api.themoviedb.org/3"

        if not self.access_token:
            raise RuntimeError("TMDB_ACCESS_TOKEN is not configured")

        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json",
        }

    @cache(ttl=CACHE_TTL_POPULAR, key_prefix="popular")
    async def get_popular_movies(self, page: int = 1):
        data = await get_json(
            f"{self.base_url}/movie/popular",
            params={"page": page},
            headers=self.headers,
        )
        return data.get("results", []) if isinstance(data, dict) else []

    @cache(ttl=CACHE_TTL_TOP_RATED, key_prefix="top_rated")
    async def get_top_rated_movies(self, page: int = 1):
        data = await get_json(
            f"{self.base_url}/movie/top_rated",
            params={"page": page},
            headers=self.headers,
        )
        return data.get("results", []) if isinstance(data, dict) else []

    @cache(ttl=CACHE_TTL_LATEST, key_prefix="latest")
    async def get_latest_movie(self):
        data = await get_json(
            f"{self.base_url}/movie/latest",
            headers=self.headers,
        )
        return data if isinstance(data, dict) else {}

    @cache(ttl=CACHE_TTL_TRENDING, key_prefix="trending")
    async def get_trending_movies(self, time_window: str = "week", page: int = 1):
        data = await get_json(
            f"{self.base_url}/trending/movie/{time_window}",
            params={"page": page},
            headers=self.headers,
        )
        return data.get("results", []) if isinstance(data, dict) else []

    async def search_movies(self, query: str, page: int = 1):
        data = await get_json(
            f"{self.base_url}/search/movie",
            params={"query": query, "page": page},
            headers=self.headers,
        )
        return data.get("results", []) if isinstance(data, dict) else []
