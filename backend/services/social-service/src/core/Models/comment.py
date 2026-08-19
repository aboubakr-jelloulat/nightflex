from sqlalchemy import Column, Integer, String, Boolean, Text, DateTime, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID 
from sqlalchemy.sql import func
from src.infrastructure.connection import Base


class Comment(Base):
    """Comment model for user reviews on movies."""
    
    __tablename__ = "comments"
    __table_args__ = {"schema": "social"}
    
    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    user_id = Column(UUID(as_uuid=True), nullable=False)
    username = Column(String, nullable=False)
    movie_id = Column(UUID(as_uuid=True), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())

