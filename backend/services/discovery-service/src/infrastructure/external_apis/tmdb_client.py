import httpx
import os
from dotenv import load_dotenv


load_dotenv()

class TMDBClient:
    def __init__(self):
        self.api_key = os.getenv("TMDB_API_KEY")
        self.base_url = "https://api.themoviedb.org/3"

    async def get_popular_movies(self, page: int = 1):
        url = f"{self.base_url}/movie/popular"
        params = {
            "api_key": self.api_key,
            "page" : page
        }
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()

            return data.get("results", [])
    


    async def get_top_rated_movies(self, page: int = 1):
        url = f"{self.base_url}/movie/top_rated"
        params = {
            "api_key" : self.api_key,
            "page" : page
        }
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()

            return data.get("results", [])



    async def get_latest_movie(self):
        url = f"{self.base_url}/movie/latest"
        params = {
            "api_key": self.api_key
        }
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params)
            response.raise_for_status()

            return response.json()
        


    async def get_trending_movies(self, time_window: str = "week", page: int = 1):
        url = f"{self.base_url}/trending/movie/{time_window}"
        params = {
            "api_key": self.api_key,
            "page": page
        }
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()

            return data.get("results", [])
        


    async def search_movies(self, query: str, page: int = 1):
        url = f"{self.base_url}/search/movie"
        params = {
            "api_key": self.api_key,
            "query": query,
            "page": page,
            "include_adult": False
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()
            return data.get("results", [])
    


    async def discover_movies(self, genre: int = None, year: int = None, min_rating: float = None, sort_by: str = "popularity.desc", page: int = 1):

        url = f"{self.base_url}/discover/movie"
        params = {
            "api_key": self.api_key,
            "sort_by": sort_by,
            "page": page,
            "include_adult": False
        }
        
        if genre:
            params["with_genres"] = genre
        if year:
            params["primary_release_year"] = year
        if min_rating:
            params["vote_average.gte"] = min_rating
        
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()
            return data.get("results", [])
        
