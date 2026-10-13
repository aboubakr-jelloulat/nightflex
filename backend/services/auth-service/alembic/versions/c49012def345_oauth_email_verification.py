"""Verify provider signup mailboxes; restart unfinished OAuth during coordinated rollout."""
from alembic import op
import sqlalchemy as sa

revision = "c49012def345"
down_revision = "b38901cde234"
branch_labels = None
depends_on = None


def upgrade():
    # Old ready drafts classify external Google mailboxes using the old trust rule.
    op.execute("DELETE FROM oauth_login_attempts")
    for name, size in (("password_hash",255),("terms_version",32),("privacy_version",32),("code_digest",128)):
        op.add_column("oauth_login_attempts", sa.Column(name,sa.String(size),nullable=True))
    for name in ("policies_accepted_at","code_expires_at","sent_at"):
        op.add_column("oauth_login_attempts",sa.Column(name,sa.DateTime(timezone=True),nullable=True))
    for name in ("generation","attempts","send_count"):
        op.add_column("oauth_login_attempts",sa.Column(name,sa.Integer(),nullable=False,server_default="0"))


def downgrade():
    op.execute("DELETE FROM oauth_login_attempts WHERE phase = 'email_pending'")
    for name in ("send_count","attempts","generation","sent_at","code_expires_at","code_digest",
                 "policies_accepted_at","privacy_version","terms_version","password_hash"):
        op.drop_column("oauth_login_attempts",name)
