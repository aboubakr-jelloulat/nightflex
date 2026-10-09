"""Retain encrypted Google credentials for password-confirmed deletion."""
from alembic import op
import sqlalchemy as sa
revision = "f50123abcd45"
down_revision = "e4f9012abcd3"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("oauth_links", sa.Column("google_refresh_token", sa.Text()))
    op.add_column("google_login_attempts", sa.Column("google_refresh_token", sa.Text()))
    op.add_column("google_login_attempts", sa.Column("consent_requested", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("google_login_attempts", sa.Column("target_user_id", sa.Uuid()))
    op.create_foreign_key("fk_google_attempt_target", "google_login_attempts", "users", ["target_user_id"], ["id"], ondelete="CASCADE")
    # Invalidate old browser verification, retaining completed revocation/cleanup progress.
    op.execute("DELETE FROM account_deletions WHERE phase NOT IN ('revoked', 'deleting')")
    for name in ("state_hash", "nonce_hash", "code_verifier", "google_token"):
        op.drop_column("account_deletions", name)


def downgrade():
    for name, kind in (("state_hash", sa.String(64)), ("nonce_hash", sa.String(64)), ("code_verifier", sa.String(128)), ("google_token", sa.Text())):
        op.add_column("account_deletions", sa.Column(name, kind))
    op.create_unique_constraint("account_deletions_state_hash_key", "account_deletions", ["state_hash"])
    op.drop_constraint("fk_google_attempt_target", "google_login_attempts", type_="foreignkey")
    for name in ("target_user_id", "consent_requested", "google_refresh_token"):
        op.drop_column("google_login_attempts", name)
    op.drop_column("oauth_links", "google_refresh_token")
