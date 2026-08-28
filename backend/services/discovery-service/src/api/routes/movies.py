from fastapi import APIRouter, HTTPException, Query, status
from src.application.movie_service import MovieHandler
from src.application.search_movies import SearchMoviesHandler


movie_service = MovieHandler()

movie_search_service = SearchMoviesHandler()

router = APIRouter(prefix="/movies", tags=["Movies"])


@router.get("/popular")
async def get_popular(page: int = Query(1, ge=1)):
    return await movie_service.popular(page)


@router.get("/top-rated")
async def get_top_rated(page: int = Query(1, ge=1)):
    return await movie_service.top_rated(page)


@router.get("/latest")
async def get_latest_movie():
    return await movie_service.latest()


@router.get("/trending")
async def get_trending(time_window: str = "week", page: int = Query(1, ge=1)):
    return await movie_service.trending(time_window, page)


@router.get("/search")
async def search_movies(query: str, page: int = Query(1, ge=1)):
    if not query or not query.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Search query cannot be empty")
    results = await movie_search_service.search(query.strip(), page)

    return results
