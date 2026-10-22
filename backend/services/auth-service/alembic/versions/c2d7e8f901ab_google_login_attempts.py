"""Add expiring, browser-bound Google sign-in attempts."""
from alembic import op
import sqlalchemy as sa

revision = "c2d7e8f901ab"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "google_login_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("browser_hash", sa.String(64), nullable=False),
        sa.Column("state_hash", sa.String(64), nullable=False),
        sa.Column("nonce_hash", sa.String(64)),
        sa.Column("code_verifier", sa.String(128)),
        sa.Column("phase", sa.String(16), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("google_sub", sa.String(255)),
        sa.Column("email", sa.String(255)),
        sa.Column("first_name", sa.String(50)),
        sa.Column("last_name", sa.String(50)),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("browser_hash"),
    )
    op.create_index("ix_google_login_attempts_expires_at", "google_login_attempts", ["expires_at"])


def downgrade() -> None:
    op.drop_table("google_login_attempts")
