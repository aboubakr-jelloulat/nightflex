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

searcher = TorrentSearcher()

async def check_torrents(movies: list) -> list:
    """Check which movies have torrents"""
    if not movies:
        return movies
    
    for movie in movies:
        # Extract year from release_date
        year = movie.get("release_date", "").split("-")[0] if movie.get("release_date") else None
        
        # Find torrent
        torrent = await searcher.find_torrent(movie["title"], year)
        movie["has_torrent"] = torrent["found"]
        movie["torrent_source"] = torrent.get("source")
        movie["torrent_link"] = torrent.get("link")
    
    return movies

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
    
    # Check which movies have torrents - only for search
    movies = result.get("results", [])
    movies = await check_torrents(movies)
    result["results"] = movies
    
    return result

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