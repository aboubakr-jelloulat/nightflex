"""Complete two-factor lifecycle and authenticated session metadata.

Revision ID: c83456def789
Revises: b72345cdef67
"""
from alembic import op, context
import sqlalchemy as sa

revision = "c83456def789"
down_revision = "b72345cdef67"
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        raise RuntimeError("2FA migration requires an online legacy-secret preflight.")
    connection = op.get_bind()
    rows = connection.execute(sa.text("SELECT id, is_2fa_enabled, two_factor_secret, password_hash FROM users WHERE is_2fa_enabled OR two_factor_secret IS NOT NULL")).mappings().all()
    if rows:
        from src.core.two_factor.crypto import encrypt, decrypt
        import pyotp
        for row in rows:
            secret = row["two_factor_secret"]
            if row["is_2fa_enabled"] and (not secret or not row["password_hash"]):
                raise RuntimeError("Legacy enabled 2FA account requires explicit repair before migration.")
            if secret:
                plain = decrypt(secret) if ":" in secret else secret
                try:
                    pyotp.TOTP(plain).at(0)
                except Exception:
                    raise RuntimeError("Invalid legacy authenticator secret; migration stopped.") from None
                connection.execute(sa.text("UPDATE users SET two_factor_secret=:secret WHERE id=:id"),
                                   {"secret": encrypt(plain), "id": row["id"]})
    op.add_column("users", sa.Column("two_factor_last_step", sa.BigInteger(), nullable=True))
    op.add_column("users", sa.Column("two_factor_enabled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("auth_version", sa.Integer(), server_default="0", nullable=False))
    op.add_column("users", sa.Column("auth_changed_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE users SET auth_version=1, auth_changed_at=CURRENT_TIMESTAMP, two_factor_enabled_at=CURRENT_TIMESTAMP WHERE is_2fa_enabled")
    op.create_check_constraint("ck_users_2fa_secret", "users", "NOT is_2fa_enabled OR two_factor_secret IS NOT NULL")
    for name, kind in (("family_id", sa.Uuid()), ("auth_version", sa.Integer()),
                       ("authenticated_at", sa.DateTime(timezone=True)), ("methods", sa.String(100)),
                       ("absolute_expires_at", sa.DateTime(timezone=True))):
        op.add_column("refresh_tokens", sa.Column(name, kind, nullable=True))
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])
    op.execute("UPDATE refresh_tokens SET revoked=true")
    op.add_column("oauth_login_attempts", sa.Column("auth_version", sa.Integer(), nullable=True))
    op.add_column("account_deletions", sa.Column("auth_version", sa.Integer(), nullable=True))
    op.execute("DELETE FROM oauth_login_attempts")
    op.create_table("two_factor_operations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("secret", sa.Text()), sa.Column("browser_hash", sa.String(64)),
        sa.Column("provider", sa.String(50)), sa.Column("provider_subject", sa.String(255)),
        sa.Column("provider_credential", sa.Text()),
        sa.Column("auth_version", sa.Integer(), nullable=False), sa.Column("methods", sa.String(100), nullable=False),
        sa.Column("authenticated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False), sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("purpose IN ('login', 'enrollment', 'replacement')", name="ck_2fa_purpose"))
    op.create_index("ix_two_factor_operations_user_id", "two_factor_operations", ["user_id"])
    op.create_index("ix_two_factor_operations_expires_at", "two_factor_operations", ["expires_at"])
    op.create_table("authentication_throttles", sa.Column("key", sa.String(64), primary_key=True),
                    sa.Column("count", sa.Integer(), nullable=False),
                    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_authentication_throttles_expires_at", "authentication_throttles", ["expires_at"])


def downgrade():
    # The old application ignores 2FA during password login. Never silently restore it.
    raise RuntimeError("Unsafe 2FA downgrade is disabled. Restore a compatible backup or deploy a forward fix.")
