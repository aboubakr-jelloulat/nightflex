"""Verify email ownership before creating password-based accounts."""
from alembic import op
import sqlalchemy as sa

revision = "a27890bcd123"
down_revision = "f16789abc012"
branch_labels = None
depends_on = None


def upgrade():
    # Refuse ambiguous identities; never rewrite or merge existing accounts.
    duplicates = op.get_bind().scalar(sa.text(
        "SELECT EXISTS (SELECT lower(email) FROM users GROUP BY lower(email) HAVING count(*) > 1)"))
    if duplicates:
        raise RuntimeError("Email uniqueness migration blocked: resolve existing case-insensitive email duplicates before retrying.")
    op.create_index("uq_users_email_lower", "users", [sa.text("lower(email)")], unique=True)
    op.create_table("pending_registrations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("browser_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("username", sa.String(50), nullable=False),
        sa.Column("first_name", sa.String(50), nullable=False),
        sa.Column("last_name", sa.String(50), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("code_digest", sa.String(128)),
        sa.Column("code_expires_at", sa.DateTime(timezone=True)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("send_count", sa.Integer(), nullable=False))
    op.create_index("ix_pending_registrations_expires_at", "pending_registrations", ["expires_at"])


def downgrade():
    op.drop_table("pending_registrations")
    op.drop_index("uq_users_email_lower", table_name="users")
