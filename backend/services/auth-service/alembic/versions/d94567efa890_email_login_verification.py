"""Email login verification; preserve existing authenticator accounts."""
from alembic import op
import sqlalchemy as sa

revision = "d94567efa890"
down_revision = "c83456def789"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("two_factor_method", sa.String(16)))
    op.execute("UPDATE users SET two_factor_method='totp' WHERE is_2fa_enabled")
    op.drop_constraint("ck_users_2fa_secret", "users", type_="check")
    op.create_check_constraint("ck_users_2fa_method", "users", "(NOT is_2fa_enabled AND two_factor_method IS NULL) OR (is_2fa_enabled AND two_factor_method IS NOT NULL AND (two_factor_method = 'email' OR (two_factor_method = 'totp' AND two_factor_secret IS NOT NULL)))")
    op.execute("DELETE FROM two_factor_operations WHERE purpose IN ('enrollment', 'replacement')")
    op.drop_constraint("ck_2fa_purpose", "two_factor_operations", type_="check")
    op.create_check_constraint("ck_2fa_purpose", "two_factor_operations", "purpose IN ('login', 'enrollment', 'replacement', 'disable', 'recovery', 'deletion', 'connection', 'email_change', 'email_new')")
    for name, kind in (("email_digest", sa.String(128)), ("email_destination", sa.String(255)),
                       ("target_email", sa.String(255)), ("code_expires_at", sa.DateTime(timezone=True)),
                       ("sent_at", sa.DateTime(timezone=True))):
        op.add_column("two_factor_operations", sa.Column(name, kind))
    for name in ("send_count", "code_generation"):
        op.add_column("two_factor_operations", sa.Column(name, sa.Integer(), server_default="0", nullable=False))


def downgrade():
    raise RuntimeError("Email verification downgrade requires a compatible backup or forward migration.")
