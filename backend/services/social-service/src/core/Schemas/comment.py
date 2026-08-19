from pydantic import BaseModel, Field, field_validator
from uuid import UUID
from datetime import datetime
from typing import Optional


class CommentBase(BaseModel):
    user_id: UUID = Field(
        ..., 
        description="User ID from Auth Service"
    )
    username: str = Field(
        ..., 
        min_length=1, 
        max_length=50,
        description="Username from Auth Service)"
    )
    movie_id: UUID = Field(
        ..., 
        description="Movie ID from Torrent Service"
    )
    content: str = Field(
        ..., 
        min_length=1, 
        max_length=1000,
        description="Comment text"
    )

    @field_validator('content')
    @classmethod
    def validate_content(cls, v: str) -> str:
        cleaned = v.strip() # Trim whitespace
        if not cleaned:
            raise ValueError('Content cannot be empty or only whitespace')
        return cleaned

    @field_validator('username')
    @classmethod
    def validate_username(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 1:
            raise ValueError('Username cannot be empty')
        return cleaned


class CommentCreate(CommentBase):
    pass


class CommentUpdate(BaseModel):

    content: Optional[str] = Field(
        None,
        min_length=1,
        max_length=1000,
        description="Updated comment text"
    )

    @field_validator('content')
    @classmethod
    def validate_content(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        
        cleaned = v.strip()
        if not cleaned:
            raise ValueError('Content cannot be empty or only whitespace')
        return cleaned


class CommentResponse(CommentBase):
    id: UUID = Field(..., description="Unique identifier for the comment")
    created_at: datetime = Field(..., description="Creation timestamp")
    updated_at: datetime = Field(..., description="Last update timestamp")

    model_config = {
        "from_attributes": True,  
        "json_schema_extra": {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "user_id": "123e4567-e89b-12d3-a456-426614174001",
                "username": "ajelloul",
                "movie_id": "1337e4567-e89b-12d3-a456-426614174002",
                "content": "dak chi nadi alkhaya dyali! Highly recommend it.",
                "created_at": "2026-08-24T10:30:00Z",
                "updated_at": "2026-08-24T10:30:00Z"
            }
        }
    }


class CommentListResponse(BaseModel):

    items: list[CommentResponse] = Field(..., description="List of comments")
    total: int = Field(..., description="Total number of comments", ge=0)
    skip: int = Field(..., description="Number of items skipped", ge=0)
    limit: int = Field(..., description="Items per page", ge=1, le=100)
    has_more: bool = Field(..., description="Whether there are more items")
    
    model_config = {
        "json_schema_extra": {
            "example": {
                "items": [
                    {
                        "id": "123e4567-e89b-12d3-a456-426614174000",
                        "user_id": "123e4567-e89b-12d3-a456-426614174001",
                        "username": "ajelloul",
                        "movie_id": "1337e4567-e89b-12d3-a456-426614174002",
                        "content": "dak chi nadi alkhaya dyali! Highly recommend it.",
                        "created_at": "2026-08-24T10:30:00Z",
                        "updated_at": "2026-08-24T10:30:00Z"
                    }
                ],
                "total": 1,
                "skip": 0,
                "limit": 10,
                "has_more": False
            }
        }
    }


class CommentCreateBulk(BaseModel):
    """
    Creates multiple comments in a single request.
    """
    items: list[CommentCreate] = Field(
        ...,
        min_length=1,
        max_length=50,
        description="List of comments to create"
    )

