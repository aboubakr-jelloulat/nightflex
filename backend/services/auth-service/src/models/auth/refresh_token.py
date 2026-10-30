from datetime import datetime
from uuid import uuid4

from sqlalchemy import String, DateTime, Boolean, ForeignKey, func, Uuid, Integer
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[object] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[object] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    family_id: Mapped[object] = mapped_column(Uuid, index=True, nullable=False)
    auth_version: Mapped[int] = mapped_column(Integer, nullable=False)
    authenticated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    methods: Mapped[str] = mapped_column(String(100), nullable=False)
    absolute_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
