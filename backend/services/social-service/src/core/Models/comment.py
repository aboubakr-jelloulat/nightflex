from sqlalchemy import Column, String, Text, DateTime, Integer
from sqlalchemy.dialects.postgresql import UUID 
from sqlalchemy.sql import func
from src.infrastructure.connection import Base


class Comment(Base):

    __tablename__ = "comments"
    __table_args__ = {"schema": "social"}
    
    id = Column(UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid())
    user_id = Column(UUID(as_uuid=True), nullable=False)
    username = Column(String, nullable=False)
    tmdb_id = Column(Integer, nullable=False, index=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now()) # onupdate: have a DB trigger
