from sqlalchemy import Column
from sqlalchemy.dialects.postgresql import UUID
from src.infrastructure.connection import Base


class DeletedAccount(Base):
    __tablename__ = "deleted_accounts"
    __table_args__ = {"schema": "social"}
    user_id = Column(UUID(as_uuid=True), primary_key=True)
