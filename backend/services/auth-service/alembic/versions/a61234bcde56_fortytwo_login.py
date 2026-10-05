"""42 OAuth browser handoffs and deletion replay barriers."""
from alembic import op
import sqlalchemy as sa

revision = "a61234bcde56"
down_revision = "f50123abcd45"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("fortytwo_login_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("browser_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("state_hash", sa.String(64), nullable=False),
        sa.Column("phase", sa.String(16), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("subject", sa.String(255)),
        sa.Column("login", sa.String(255)),
        sa.Column("email", sa.String(255)),
        sa.Column("first_name", sa.String(50)),
        sa.Column("last_name", sa.String(50)),
        sa.Column("picture_url", sa.String(2048)))
    op.create_index("ix_fortytwo_login_attempts_expires_at", "fortytwo_login_attempts", ["expires_at"])
    op.create_table("deleted_fortytwo_identities",
        sa.Column("subject_hash", sa.String(64), primary_key=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))


def downgrade():
    op.drop_table("deleted_fortytwo_identities")
    op.drop_index("ix_fortytwo_login_attempts_expires_at", table_name="fortytwo_login_attempts")
    op.drop_table("fortytwo_login_attempts")
