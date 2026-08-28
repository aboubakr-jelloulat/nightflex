import httpx
import os
from dotenv import load_dotenv
from src.infrastructure.cache.decorator import cache


load_dotenv()

CACHE_TTL_POPULAR: int = 3600
CACHE_TTL_TOP_RATED: int = 3600 * 6
CACHE_TTL_LATEST: int = 3600
CACHE_TTL_TRENDING: int = 3600
CACHE_TTL_SEARCH: int = 60 * 5

class TMDBClient:
    def __init__(self):
        self.api_key = os.getenv("TMDB_API_KEY")
        self.base_url = "https://api.themoviedb.org/3"

        if not self.api_key:
            raise RuntimeError("TMDB_API_KEY is not configured")


    def _handle_exceptions(self, exc):
        if isinstance(exc, httpx.RequestError):
            raise RuntimeError(f"An error occurred while requesting {exc.request.url!r}.") from exc

        if isinstance(exc, httpx.HTTPStatusError):
            raise RuntimeError(
                f"Error response {exc.response.status_code} "
                f"while requesting {exc.request.headers.get('Host')!r}.") from exc


    @cache(ttl=CACHE_TTL_POPULAR, key_prefix="popular")
    async def get_popular_movies(self, page: int = 1):
        url = f"{self.base_url}/movie/popular"
        params = {
            "api_key": self.api_key,
            "page": page
        }
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            self._handle_exceptions(exc)
            return []
        
        return data.get("results", [])


    @cache(ttl=CACHE_TTL_TOP_RATED, key_prefix="top_rated")
    async def get_top_rated_movies(self, page: int = 1):
        url = f"{self.base_url}/movie/top_rated"
        params = {
            "api_key": self.api_key,
            "page": page
        }
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            self._handle_exceptions(exc)
            return []
        
        return data.get("results", [])


    @cache(ttl=CACHE_TTL_LATEST, key_prefix="latest")
    async def get_latest_movie(self):
        url = f"{self.base_url}/movie/latest"
        params = {
            "api_key": self.api_key
        }
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            self._handle_exceptions(exc)
            return {}
        
        return response.json()


    @cache(ttl=CACHE_TTL_TRENDING, key_prefix="trending")
    async def get_trending_movies(self, time_window: str = "week", page: int = 1):
        url = f"{self.base_url}/trending/movie/{time_window}"
        params = {
            "api_key": self.api_key,
            "page": page
        }
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            self._handle_exceptions(exc)
            return []

        return data.get("results", [])

    @cache(ttl=CACHE_TTL_SEARCH, key_prefix="search")
    async def search_movies(self, query: str, page: int = 1):
        url = f"{self.base_url}/search/movie"
        params = {
            "api_key": self.api_key,
            "query": query,
            "page": page,
            "include_adult": False
        }
        
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            self._handle_exceptions(exc)
            return []
        
        return data.get("results", [])
