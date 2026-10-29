from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from src.infrastructure.repositories.saved_movie_repository import SavedMovieRepository
from src.core.Schemas.saved_movie import (
    SavedMovieCreate,
    SavedMovieResponse,
    SavedMovieListResponse
)
from src.core.auth import CurrentUser


class SavedMovieService:
    """SavedMovie Business logic """
    def __init__(self, repository: SavedMovieRepository):
        self.repository = repository


    async def create_saved_movie(self, data: SavedMovieCreate, user: CurrentUser) -> SavedMovieResponse:
        """Create a new saved movie"""
        existing = await self.repository.get_saved_movie_by_user_and_tmdb(user.user_id, data.tmdb_id)
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Movie already saved by this user"
            )
        try:
            db_saved_movie = await self.repository.create(data, user.user_id)
        except IntegrityError as exc:
            # 23505 when unique constraint violation occurs duplicate entry
            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Movie already saved by this user") from None
            raise
        return SavedMovieResponse.model_validate(db_saved_movie)


    async def get_user_saved_movies(self, user_id: UUID,
            offset: int = 0, limit: int = 10) -> SavedMovieListResponse:
        """Get saved movies for a user"""
        saved_movies, total = await self.repository.get_saved_movies_by_user(user_id, offset, limit)
        return SavedMovieListResponse(
            items=[SavedMovieResponse.model_validate(s) for s in saved_movies],
            total=total,
            skip=offset,
            limit=limit,
            has_more=(offset + len(saved_movies)) < total
        )


    async def delete_saved_movie(self, saved_movie_id: UUID, user_id: UUID) -> str:
        """Delete a saved movie"""
        existing = await self.repository.get_saved_movie_by_id(saved_movie_id)
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Saved movie not found"
            )
        if existing.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not your saved movie"
            )
        deleted = await self.repository.delete(saved_movie_id)
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Saved movie not found"
            )
        return f"Saved movie with ID {saved_movie_id} deleted successfully"
