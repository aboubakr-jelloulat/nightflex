from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base


class FortyTwoLoginAttempt(Base):
    __tablename__ = "fortytwo_login_attempts"

    id: Mapped[object] = mapped_column(Uuid, primary_key=True, default=uuid4)
    browser_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    state_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    phase: Mapped[str] = mapped_column(String(16), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    subject: Mapped[str | None] = mapped_column(String(255))
    login: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(255))
    first_name: Mapped[str | None] = mapped_column(String(50))
    last_name: Mapped[str | None] = mapped_column(String(50))
    picture_url: Mapped[str | None] = mapped_column(String(2048))
