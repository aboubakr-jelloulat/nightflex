from sqlalchemy import Column, String, Text, Integer
from sqlalchemy.dialects.postgresql import UUID 
from sqlalchemy.sql import func
from src.infrastructure.connection import Base


class SavedMovie(Base):

    __tablename__ = "saved_movies"
    __table_args__ = {"schema": "social"}
    
    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    user_id = Column(UUID(as_uuid=True), nullable=False)
    tmdb_id = Column(Integer, nullable=False)
    movie_title = Column(String, nullable=True)
    movie_poster_path = Column(String, nullable=True)
    magnet_uri = Column(Text, nullable=True)
    torrent_url = Column(Text, nullable=True)
