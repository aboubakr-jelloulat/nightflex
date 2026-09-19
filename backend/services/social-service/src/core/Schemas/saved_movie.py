from pydantic import BaseModel, Field
from uuid import UUID
from typing import Optional


class SavedMovieCreate(BaseModel):
    user_id: UUID = Field(..., description="User ID from Auth Service")
    tmdb_id: int = Field(..., gt=0, description="TMDB Movie ID")
    movie_title: Optional[str] = Field(None, max_length=255)
    movie_poster_path: Optional[str] = Field(None, max_length=255)
    magnet_uri: Optional[str] = Field(None, description="Magnet URI for streaming")
    torrent_url: Optional[str] = Field(None, description="Torrent file URL")


class SavedMovieResponse(BaseModel):
    id: UUID
    user_id: UUID
    tmdb_id: int
    movie_title: Optional[str]
    movie_poster_path: Optional[str]
    magnet_uri: Optional[str]
    torrent_url: Optional[str]

    model_config = {"from_attributes": True}


class SavedMovieListResponse(BaseModel):
    items: list[SavedMovieResponse]
    total: int = Field(..., ge=0)
    skip: int = Field(..., ge=0)
    limit: int = Field(..., ge=1, le=100)
    has_more: bool