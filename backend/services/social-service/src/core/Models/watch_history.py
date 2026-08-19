from sqlalchemy import Column, Integer, String, Boolean, Text, DateTime, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID 
from sqlalchemy.sql import func
from src.infrastructure.connection import Base



# inherit from Base to connected to the database and be a ORM model
class WatchHistory(Base):
    """Watch history model for tracking user movie progress."""
    
    __tablename__ = "watch_history"
    __table_args__ = (
        UniqueConstraint('user_id', 'movie_id', name='uq_watch_history_user_movie'),
        {"schema": "social"}
    )
    # UniqueConstraint : User A watching Movie 123 twice  would not  create duplicate records

    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    user_id = Column(UUID(as_uuid=True), nullable=False)
    movie_id = Column(UUID(as_uuid=True), nullable=False)
    movie_title = Column(String, nullable=True)
    movie_poster_path = Column(String, nullable=True)
    progress_seconds = Column(Integer, nullable=False, server_default='0')
    completed = Column(Boolean, nullable=False, server_default='false')
    last_watched_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


