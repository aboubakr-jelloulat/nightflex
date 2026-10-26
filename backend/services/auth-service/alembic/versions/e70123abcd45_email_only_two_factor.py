from alembic import op
import sqlalchemy as sa

revision = "e70123abcd45"
down_revision = "b39012cde345"
branch_labels = None
depends_on = None

EMAIL_ONLY = "(NOT is_2fa_enabled AND two_factor_method IS NULL) OR (is_2fa_enabled AND two_factor_method IS NOT NULL AND two_factor_method = 'email')"


def upgrade():
    affected = "SELECT id FROM users WHERE two_factor_method = 'totp'"
    op.execute(
        f"UPDATE refresh_tokens SET revoked=true WHERE user_id IN ({affected}) OR 'otp' = ANY(string_to_array(methods, ','))"
    )
    op.execute(
        f"DELETE FROM two_factor_operations WHERE user_id IN ({affected}) OR 'otp' = ANY(string_to_array(methods, ','))"
    )
    op.execute(f"UPDATE password_reset_tokens SET used=true WHERE user_id IN ({affected})")
    op.execute(f"UPDATE users SET auth_version=auth_version+1, auth_changed_at=now() WHERE id IN ({affected})")
    op.execute("UPDATE users SET two_factor_method='email' WHERE two_factor_method='totp' AND is_2fa_enabled")
    op.drop_constraint("ck_users_2fa_method", "users", type_="check")
    op.drop_column("users", "two_factor_secret")
    op.drop_column("users", "two_factor_last_step")
    op.drop_column("two_factor_operations", "secret")
    op.create_check_constraint("ck_users_2fa_method", "users", EMAIL_ONLY)


def downgrade():
    op.drop_constraint("ck_users_2fa_method", "users", type_="check")
    op.add_column("users", sa.Column("two_factor_secret", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("two_factor_last_step", sa.BigInteger(), nullable=True))
    op.add_column("two_factor_operations", sa.Column("secret", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_users_2fa_method",
        "users",
        "(NOT is_2fa_enabled AND two_factor_method IS NULL) OR (is_2fa_enabled AND two_factor_method IS NOT NULL AND (two_factor_method = 'email' OR (two_factor_method = 'totp' AND two_factor_secret IS NOT NULL)))",
    )
