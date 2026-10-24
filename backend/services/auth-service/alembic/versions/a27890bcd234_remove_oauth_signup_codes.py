"""Retire OAuth signup codes; leave normal registration verification intact.

Deploy with the matching frontend/backend. Pending email attempts must restart.
"""
from alembic import op
import sqlalchemy as sa

revision = "a27890bcd234"
down_revision = "d50123efa456"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("DELETE FROM oauth_login_attempts WHERE phase = 'email_pending'")
    for name in ("code_digest", "code_expires_at", "sent_at", "generation", "attempts", "send_count"):
        op.drop_column("oauth_login_attempts", name)


def downgrade():
    # Restart unfinished OAuth flows rather than retroactively imposing email proof.
    op.execute("DELETE FROM oauth_login_attempts")
    op.add_column("oauth_login_attempts", sa.Column("code_digest", sa.String(128), nullable=True))
    for name in ("code_expires_at", "sent_at"):
        op.add_column("oauth_login_attempts", sa.Column(name, sa.DateTime(timezone=True), nullable=True))
    for name in ("generation", "attempts", "send_count"):
        op.add_column("oauth_login_attempts", sa.Column(name, sa.Integer(), nullable=False, server_default="0"))
