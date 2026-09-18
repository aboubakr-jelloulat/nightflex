from datetime import datetime
from uuid import uuid4

from sqlalchemy import String, DateTime, Boolean, ForeignKey, func, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from src.models.base import Base


class TwoFactorRecoveryCode(Base):
    __tablename__ = "two_factor_recovery_codes"

    id: Mapped[object] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[object] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    code_hash: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())