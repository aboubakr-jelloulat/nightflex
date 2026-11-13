from fastapi import APIRouter, Body, HTTPException, Query, status
from fastapi.params import Depends
from src.application.movie_service import MovieHandler
from src.application.search_movies import SearchMoviesHandler
from src.core.auth import get_current_user, CurrentUser


movie_service = MovieHandler()

movie_search_service = SearchMoviesHandler()

router = APIRouter(prefix="/movies", tags=["Movies"])
internal_router = APIRouter(prefix="/internal", tags=["internal"])


@internal_router.post("/torrent-source")
async def torrent_source(tmdb_id: int = Body(..., embed=True, gt=0),
    _: CurrentUser = Depends(get_current_user)):
    """Get a trusted torrent source for a movie by its TMDB ID. This endpoint is intended for internal use only."""
    source = await movie_search_service.resolve_torrent_source(tmdb_id)
    if source is None:
        raise HTTPException(status_code=404, detail="No trusted torrent source is available")
    return source


@router.get("/popular")
async def get_popular(page: int = Query(1, ge=1, le=500)):
    return await movie_service.popular(page)


@router.get("/top-rated")
async def get_top_rated(page: int = Query(1, ge=1, le=500)):
    return await movie_service.top_rated(page)


@router.get("/trending")
async def get_trending(time_window: str = Query("week", pattern="^(day|week)$"), page: int = Query(1, ge=1, le=500)):
    return await movie_service.trending(time_window, page)


@router.get("/search")
async def search_movies(
    query: str = Query(..., min_length=1, max_length=100), page: int = Query(1, ge=1, le=500), _: CurrentUser = Depends(get_current_user)):
    query = query.strip()
    if not query:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="query must not be blank")
    result = await movie_search_service.search(query, page)
    
    return result
