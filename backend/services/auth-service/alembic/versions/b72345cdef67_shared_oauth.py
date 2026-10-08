"""Consolidate OAuth handoffs and deletion barriers; preserve accounts and links.

Requires a coordinated auth-service rollout: unfinished sign-ins restart.
"""
from alembic import op
import sqlalchemy as sa

revision = "b72345cdef67"
down_revision = "a61234bcde56"
branch_labels = None
depends_on = None


def attempt_columns():
    return [sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("browser_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("state_hash", sa.String(64), nullable=False),
        sa.Column("phase", sa.String(16), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("email", sa.String(255)), sa.Column("first_name", sa.String(50)),
        sa.Column("last_name", sa.String(50)), sa.Column("picture_url", sa.String(2048))]


def google_columns(credential="google_refresh_token", target_constraint="fk_google_attempt_target"):
    return [sa.Column("nonce_hash", sa.String(64)), sa.Column("code_verifier", sa.String(128)),
        sa.Column("target_user_id", sa.Uuid(), sa.ForeignKey("users.id", name=target_constraint, ondelete="CASCADE")),
        sa.Column("consent_requested", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(credential, sa.Text())]


def barrier_columns():
    return [sa.Column("subject_hash", sa.String(64), primary_key=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False)]


def upgrade():
    op.create_table("oauth_login_attempts", *attempt_columns(), *google_columns("provider_credential", "fk_oauth_attempt_target"),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("subject", sa.String(255)), sa.Column("username_seed", sa.String(255)),
        sa.Column("email_verified", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_index("ix_oauth_login_attempts_expires_at", "oauth_login_attempts", ["expires_at"])
    op.create_index("ix_oauth_login_attempts_provider", "oauth_login_attempts", ["provider"])
    op.create_table("deleted_oauth_identities", sa.Column("provider", sa.String(50), primary_key=True), *barrier_columns())
    for provider, prefix in (("google", "google"), ("42", "fortytwo")):
        op.execute(sa.text(f"INSERT INTO deleted_oauth_identities (provider, subject_hash, deleted_at, expires_at) "
                          f"SELECT '{provider}', subject_hash, deleted_at, expires_at FROM deleted_{prefix}_identities"))
        op.drop_table(prefix + "_login_attempts")
        op.drop_table("deleted_" + prefix + "_identities")


def downgrade():
    # Accounts, OAuth links and encrypted Google credentials are never modified.
    for provider, prefix in (("google", "google"), ("42", "fortytwo")):
        columns = attempt_columns()
        if provider == "google":
            columns += google_columns() + [sa.Column("google_sub", sa.String(255))]
        else:
            columns += [sa.Column("subject", sa.String(255)), sa.Column("login", sa.String(255))]
        op.create_table(prefix + "_login_attempts", *columns)
        op.create_index("ix_" + prefix + "_login_attempts_expires_at", prefix + "_login_attempts", ["expires_at"])
        op.create_table("deleted_" + prefix + "_identities", *barrier_columns())
        op.execute(sa.text(f"INSERT INTO deleted_{prefix}_identities (subject_hash, deleted_at, expires_at) "
                          f"SELECT subject_hash, deleted_at, expires_at FROM deleted_oauth_identities WHERE provider = '{provider}'"))
    op.drop_table("oauth_login_attempts")
    op.drop_table("deleted_oauth_identities")
