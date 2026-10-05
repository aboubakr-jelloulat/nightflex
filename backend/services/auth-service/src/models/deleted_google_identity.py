from datetime import datetime
from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column
from src.models.base import Base


class DeletedGoogleIdentity(Base):
    """Short-lived replay barrier, not an account or permanent email block."""
    __tablename__ = "deleted_google_identities"
    subject_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    deleted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
