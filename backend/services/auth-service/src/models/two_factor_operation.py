from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base


class TwoFactorOperation(Base):
    __tablename__ = "two_factor_operations"
    __table_args__ = (
        CheckConstraint("attempts >= 0 AND send_count >= 0 AND code_generation >= 0", name="ck_2fa_counters"),
        CheckConstraint(
            "purpose IN ('login', 'disable', 'deletion', 'connection', 'email_change', 'email_new', 'enrollment')",
            name="ck_2fa_purpose",
        ),
    )

    id: Mapped[object] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[object] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(16))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    browser_hash: Mapped[str | None] = mapped_column(String(64))
    oauth_link_pending: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    provider: Mapped[str | None] = mapped_column(String(50))
    provider_subject: Mapped[str | None] = mapped_column(String(255))
    provider_credential: Mapped[str | None] = mapped_column(Text)
    auth_version: Mapped[int] = mapped_column(Integer)
    methods: Mapped[str] = mapped_column(String(100))
    authenticated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_digest: Mapped[str | None] = mapped_column(String(128))
    email_destination: Mapped[str | None] = mapped_column(String(255))
    target_email: Mapped[str | None] = mapped_column(String(255))
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    send_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    code_generation: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class AuthenticationThrottle(Base):
    __tablename__ = "authentication_throttles"
    __table_args__ = (CheckConstraint("count >= 0", name="ck_throttle_count"),)

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
