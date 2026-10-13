from datetime import datetime
from uuid import uuid4

from sqlalchemy import String, DateTime, Boolean, Text, LargeBinary, func, Uuid, Integer, BigInteger, CheckConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("(NOT is_2fa_enabled AND two_factor_method IS NULL) OR (is_2fa_enabled AND two_factor_method IS NOT NULL AND (two_factor_method = 'email' OR (two_factor_method = 'totp' AND two_factor_secret IS NOT NULL)))", name="ck_users_2fa_method"),)

    id: Mapped[object] = mapped_column(Uuid, primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_2fa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    two_factor_method: Mapped[str | None] = mapped_column(String(16))
    two_factor_secret: Mapped[str | None] = mapped_column(Text, nullable=True)
    two_factor_last_step: Mapped[int | None] = mapped_column(BigInteger)
    two_factor_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    auth_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    auth_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_name: Mapped[str] = mapped_column(String(50), nullable=False)
    last_name: Mapped[str] = mapped_column(String(50), nullable=False)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    avatar_data: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    avatar_content_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    terms_version: Mapped[str | None] = mapped_column(String(32))
    privacy_version: Mapped[str | None] = mapped_column(String(32))
    policies_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    @property
    def has_avatar(self) -> bool:
        return self.avatar_data is not None


Index("uq_users_email_lower", func.lower(User.email), unique=True)
