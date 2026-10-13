"""Stage email enrollment and retire unverified enrollment sessions."""
from alembic import op

revision = "d50123efa456"
down_revision = "c49012def345"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_2fa_purpose", "two_factor_operations", type_="check")
    op.create_check_constraint("ck_2fa_purpose", "two_factor_operations",
        "purpose IN ('login','disable','deletion','connection','email_change','email_new','enrollment')")
    # Bump affected accounts once and invalidate every old operation/session.
    affected = "SELECT DISTINCT user_id FROM refresh_tokens WHERE NOT revoked AND expires_at > now() AND absolute_expires_at > now() AND 'email_enrollment' = ANY(string_to_array(methods, ','))"
    op.execute(f"UPDATE users SET auth_version=auth_version+1, auth_changed_at=now() WHERE id IN ({affected})")
    op.execute(f"DELETE FROM two_factor_operations WHERE user_id IN ({affected})")
    op.execute(f"UPDATE password_reset_tokens SET used=true WHERE user_id IN ({affected})")
    op.execute(f"UPDATE refresh_tokens SET revoked=true WHERE user_id IN ({affected})")


def downgrade():
    op.execute("DELETE FROM two_factor_operations WHERE purpose='enrollment'")
    op.drop_constraint("ck_2fa_purpose", "two_factor_operations", type_="check")
    op.create_check_constraint("ck_2fa_purpose", "two_factor_operations",
        "purpose IN ('login','disable','deletion','connection','email_change','email_new')")
    # Previously invalidated sessions deliberately stay invalidated.
