"""A schema (Pydantic model) is a data validation and serialization layer
    that sits between your API and your database models. Pydantic schemas = FluentValidation in .NET
"""
from pydantic import BaseModel, Field, computed_field, field_validator, model_validator
from uuid import UUID
from datetime import datetime
from typing import Optional


"""... Ellipsis tells Pydantic that the field is strictly required. 
    This field does not have a default value, and the user must provide it.
"""
class WatchHistoryBase(BaseModel):
    tmdb_id: int = Field(..., gt=0, description="TMDB Movie ID from Torrent Service")

    movie_title: Optional[str] = Field(None, max_length=255)

    movie_poster_path: Optional[str] = Field (None, max_length=4096)

    magnet_uri: Optional[str] = Field(None, max_length=8192, description="Magnet URI for streaming")

    torrent_url: Optional[str] = Field(None, max_length=8192, description="Torrent file URL")

    progress_seconds: int = Field(0, ge=0)

    movie_duration_seconds: int = Field(..., gt=0, description="Total movie length in seconds") 

    completed: bool = Field(False, description= "the movie is fully watched")

    @field_validator('progress_seconds')
    @classmethod
    def validate_progress(cls, value: int) -> int:
        """Ensure progress is not negative"""
        if value < 0:
            raise ValueError("Progress can't be negative")
        return value
    
    @field_validator('movie_duration_seconds') 
    @classmethod
    def validate_duration(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Movie duration must be greater than 0")
        return value

    @model_validator(mode="after")
    def progress_fits_duration(self):
        if self.progress_seconds > self.movie_duration_seconds:
            raise ValueError("Progress cannot exceed movie duration")
        return self
    

class WatchHistoryCreate(WatchHistoryBase):
    pass # No additional fields needed inherits everything


class WatchHistoryUpdate(BaseModel):
    progress_seconds: Optional[int] = Field(None, ge=0)
    
    completed: Optional[bool] = Field(None)

    magnet_uri: Optional[str] = Field(None, max_length=8192, description="Update magnet URI")

    torrent_url: Optional[str] = Field(None, max_length=8192, description="Update torrent URL")
    
    @field_validator('progress_seconds')
    @classmethod
    def validate_progress(cls, value: Optional[int]) -> Optional[int]:
        if value is not None and value < 0:
            raise ValueError("Progress can't be negative")
        return value
    

class WatchHistoryResponse(WatchHistoryBase):
    id: UUID = Field(description="Primary key of the watch history")
    user_id: UUID = Field(..., description="User ID from Auth Service")
    last_watched_at: datetime =Field(...)
    @computed_field 
    @property
    def progress_percentage(self) -> float:
        """Calculate progress percentage based on duration."""
        if self.movie_duration_seconds <= 0:
            return 0.0
        return round((self.progress_seconds / self.movie_duration_seconds) * 100, 2)

    model_config = {
        "from_attributes": True,    # Converts SQLAlchemy models to dict automatically
    }

class WatchHistoryListResponse(BaseModel):
    items: list[WatchHistoryResponse] = Field(..., description="List of watch history entries")
    total: int = Field(..., description="Total number of watch history entries", ge=0)
    skip: int = Field(..., description="Number of items skipped", ge=0)
    limit: int = Field(..., description="Items per page", ge=1, le=100)
    has_more: bool = Field(..., description="Whether there are more items")
