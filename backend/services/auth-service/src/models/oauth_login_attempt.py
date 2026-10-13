from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, Uuid, func, Integer
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base


class OAuthLoginAttempt(Base):
    __tablename__ = "oauth_login_attempts"

    provider: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    username_seed: Mapped[str | None] = mapped_column(String(255))
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    id: Mapped[object] = mapped_column(Uuid, primary_key=True, default=uuid4)
    browser_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    state_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    nonce_hash: Mapped[str | None] = mapped_column(String(64))
    code_verifier: Mapped[str | None] = mapped_column(String(128))
    phase: Mapped[str] = mapped_column(String(16), nullable=False)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    subject: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(255))
    first_name: Mapped[str | None] = mapped_column(String(50))
    last_name: Mapped[str | None] = mapped_column(String(50))
    target_user_id: Mapped[object | None] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"))
    auth_version: Mapped[int | None] = mapped_column(Integer)
    consent_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    provider_credential: Mapped[str | None] = mapped_column(Text)
    picture_url: Mapped[str | None] = mapped_column(String(2048))

    password_hash: Mapped[str | None] = mapped_column(String(255))
    terms_version: Mapped[str | None] = mapped_column(String(32))
    privacy_version: Mapped[str | None] = mapped_column(String(32))
    policies_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    code_digest: Mapped[str | None] = mapped_column(String(128))
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    generation: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    send_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
