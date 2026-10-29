from uuid import UUID
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from src.infrastructure.repositories.saved_movie_repository import SavedMovieRepository
from src.application.saved_movie import SavedMovieService
from src.infrastructure.connection import get_async_session
from src.core.auth import get_current_user, CurrentUser
from src.core.Schemas.saved_movie import (
    SavedMovieCreate,
    SavedMovieResponse,
    SavedMovieListResponse
)

router = APIRouter(prefix="/saved-movies", tags=["SavedMovies"])


def get_saved_movie_service(session: AsyncSession = Depends(get_async_session)):
    repository = SavedMovieRepository(session)
    return SavedMovieService(repository)


@router.post("/", response_model=SavedMovieResponse, status_code=status.HTTP_201_CREATED)
async def create_saved_movie(data: SavedMovieCreate, user: CurrentUser = Depends(get_current_user), service: SavedMovieService = Depends(get_saved_movie_service)):
    """Create a new saved movie"""

    return await service.create_saved_movie(data, user)


@router.get("/me", response_model=SavedMovieListResponse)
async def get_my_saved_movies(user: CurrentUser = Depends(get_current_user), offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), service: SavedMovieService = Depends(get_saved_movie_service)):
    """Get all saved movies for the authenticated user"""

    return await service.get_user_saved_movies(user.user_id, offset, limit)


@router.delete("/{saved_movie_id}", response_model=str)
async def delete_saved_movie(saved_movie_id: UUID, user: CurrentUser = Depends(get_current_user), service: SavedMovieService = Depends(get_saved_movie_service)):
    """Delete a saved movie"""

    return await service.delete_saved_movie(saved_movie_id, user.user_id)
