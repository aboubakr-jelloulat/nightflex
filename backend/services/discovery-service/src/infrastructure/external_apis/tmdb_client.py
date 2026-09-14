import httpx
import os
from dotenv import load_dotenv
from src.infrastructure.cache.decorator import cache


load_dotenv()

CACHE_TTL_POPULAR: int = 3600 * 6
CACHE_TTL_TOP_RATED: int = 3600 * 12
CACHE_TTL_LATEST: int = 3600
CACHE_TTL_TRENDING: int = 3600 * 2

class TMDBClient:
    def __init__(self):
        self.access_token = os.getenv("TMDB_ACCESS_TOKEN")
        self.base_url = "https://api.themoviedb.org/3"

        if not self.access_token:
            raise RuntimeError("TMDB_ACCESS_TOKEN is not configured")
        
        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json"
        }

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
        params = {"page": page}
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params, headers=self.headers)
                response.raise_for_status()
                return response.json().get("results", [])
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            self._handle_exceptions(exc)


    @cache(ttl=CACHE_TTL_TOP_RATED, key_prefix="top_rated")
    async def get_top_rated_movies(self, page: int = 1):
        url = f"{self.base_url}/movie/top_rated"
        params = {"page": page}
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params, headers=self.headers)
                response.raise_for_status()
                return response.json().get("results", [])
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            self._handle_exceptions(exc)


    @cache(ttl=CACHE_TTL_LATEST, key_prefix="latest")
    async def get_latest_movie(self):
        url = f"{self.base_url}/movie/latest"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, headers=self.headers)
                response.raise_for_status()
                return response.json()
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            self._handle_exceptions(exc)


    @cache(ttl=CACHE_TTL_TRENDING, key_prefix="trending")
    async def get_trending_movies(self, time_window: str = "week", page: int = 1):
        url = f"{self.base_url}/trending/movie/{time_window}"
        params = {"page": page}
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params, headers=self.headers)
                response.raise_for_status()
                return response.json().get("results", [])
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            self._handle_exceptions(exc)


    async def search_movies(self, query: str, page: int = 1):
        url = f"{self.base_url}/search/movie"
        params = {
            "query": query,
            "page": page
        }
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params, headers=self.headers)
                response.raise_for_status()
                return response.json().get("results", [])
        except (httpx.RequestError, httpx.HTTPStatusError) as exc:
            self._handle_exceptions(exc)
