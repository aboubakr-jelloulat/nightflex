from http.client import HTTPException
from typing import Optional
from fastapi import APIRouter, Query
from src.application.queries.discover_movies import DiscoverMoviesHandler
from src.application.queries.get_popular_movies import GetPopularMoviesHandler
from src.application.queries.get_top_rated_movies import GetTopRatedMoviesHandler
from src.application.queries.get_latest_movie import GetLatestMovieHandler
from src.application.queries.get_tranding_movies import GetTrendingMoviesHandler
from src.application.queries.search_movies import SearchMoviesHandler
from src.infrastructure.external_apis.torrent_searcher import TorrentSearcher

router = APIRouter()

@router.get("/movies/popular")
async def get_popular(page: int = 1):
    handler = GetPopularMoviesHandler()
    movies = await handler.handle(page)
    return movies 

@router.get("/movies/top-rated")
async def get_top_rated(page: int = 1):
    handler = GetTopRatedMoviesHandler()
    movies = await handler.handle(page)
    return movies 

@router.get("/movies/latest")
async def get_latest_movie():
    handler = GetLatestMovieHandler()
    movie = await handler.handle()
    return movie 

@router.get("/movies/trending")
async def get_trending(time_window: str = "week", page: int = 1):
    handler = GetTrendingMoviesHandler()
    movies = await handler.handle(time_window, page)
    return movies 

@router.get("/movies/search")
async def search_movies(query: str, page: int = Query(1, ge=1)):
    if not query or len(query.strip()) < 1:
        raise HTTPException(status_code=400, detail="Search query is required")
    handler = SearchMoviesHandler()
    result = await handler.handle(query, page)
    
    movies = result.get("results", [])
    return movies

## Filter
@router.get("/movies/discover")
async def discover_movies(
    genre: Optional[int] = None,
    year: Optional[int] = None,
    min_rating: Optional[float] = None,
    sort_by: str = "popularity.desc",
    page: int = Query(1, ge=1)
):
    """Discover movies with filters"""
    handler = DiscoverMoviesHandler()
    movies = await handler.handle(genre, year, min_rating, sort_by, page)
    return movies 