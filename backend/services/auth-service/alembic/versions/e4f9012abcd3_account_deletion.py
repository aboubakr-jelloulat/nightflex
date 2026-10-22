"""Track single-use account deletion verification and cleanup progress."""
from alembic import op
import sqlalchemy as sa
revision = "e4f9012abcd3"
down_revision = "d3e8f9012abc"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("google_login_attempts", sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_table("deleted_google_identities",
        sa.Column("subject_hash", sa.String(64), primary_key=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("account_deletions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("browser_hash", sa.String(64), nullable=False),
        sa.Column("phase", sa.String(16), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state_hash", sa.String(64), unique=True),
        sa.Column("nonce_hash", sa.String(64)), sa.Column("code_verifier", sa.String(128)),
        sa.Column("google_token", sa.Text()))


def downgrade():
    op.drop_table("account_deletions")
    op.drop_table("deleted_google_identities")
    op.drop_column("google_login_attempts", "started_at")
