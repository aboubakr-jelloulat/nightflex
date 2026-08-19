"""A schema (Pydantic model) is a data validation and serialization layer
    that sits between your API and your database models. Pydantic schemas = FluentValidation in .NET
"""
from pydantic import BaseModel, Field, field_validator
from uuid import UUID
from datetime import datetime
from typing import Optional


"""... Ellipsis tells Pydantic that the field is strictly required. 
    This field does not have a default value, and the user must provide it.
"""
class WatchHistoryBase(BaseModel):
    user_id: UUID = Field(
        ..., 
        description="User ID from Auth Service"
    )

    movie_id: UUID = Field(
        ..., 
        description="Movie ID from Torrent Service",
        ge=1
    )

    movie_title: Optional[str] = Field(
        None,
        max_length=255
    )

    movie_poster_path: Optional[str] = Field (
        None,
        max_length=4096
    )

    progress_seconds: int = Field(
        0,
        ge=0
    )

    completed: bool = Field(
        False,
        description= "the movie is fully watched"
    )

    @field_validator('progress_seconds')
    @classmethod
    def validate_progress(cls, value: int) -> int:
        """Ensure progress is not negative"""
        if value < 0:
            raise ValueError("Progress can't be negative")
        return value
    

class WatchHistoryCreate(WatchHistoryBase):
    pass # No additional fields needed inherits everything


class WatchHistoryUpdate(BaseModel):
    progress_seconds: Optional[int] = Field(
        None,
        ge=0
    )
    
    completed: Optional[bool] = Field(None)
    
    @field_validator('progress_seconds')
    @classmethod
    def validate_progress(cls, value: Optional[int]) -> Optional[int]:
        if value is not None and value < 0:
            raise ValueError("Progress can't be negative")
        return value
    

class WatchHistoryResponse(WatchHistoryBase):
    id: UUID = Field(description="Primary key of the watch history")
    last_watched_at: datetime =Field(...)

    model_config = {
        "from_attributes": True,    # Converts SQLAlchemy models to dict automatically
        "json_schema_extra": {      # Provides example data for Swagger docs
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "user_id": "123e4567-e89b-12d3-a456-426614174001",
                "movie_id": "999e4567-e89b-12d3-a456-426614174002",
                "movie_title": "Inception 2010",
                "movie_poster_path": "/path/inception.jpg",
                "progress_seconds": 3600,
                "completed": False,
                "last_watched_at": "2026-08-24T23:30:00Z"
            }
        }
    }


class WatchHistoryCreateBulk(BaseModel):
    items: list[WatchHistoryCreate] = Field(
        ...,
        min_length=1,
        max_length= 100,
        description= "Create multiple watch history entries in a single request"
    )



