"""Retire recovery codes only after existing users and sessions are clear."""
from alembic import op
import sqlalchemy as sa

revision = "e05678fab901"
down_revision = "d94567efa890"
branch_labels = None
depends_on = None


def upgrade():
    # Prevent old workers from issuing/consuming codes or rotating sessions
    # between the inventory and cleanup. Alembic holds these locks to commit.
    op.execute("LOCK TABLE users, refresh_tokens, two_factor_operations, two_factor_recovery_codes IN EXCLUSIVE MODE")
    connection = op.get_bind()
    unused = connection.scalar(sa.text("SELECT count(*) FROM two_factor_recovery_codes WHERE NOT used"))
    sessions = connection.scalar(sa.text("""
        SELECT count(*) FROM refresh_tokens
        WHERE NOT revoked AND expires_at > now()
          AND (absolute_expires_at IS NULL OR absolute_expires_at > now())
          AND strpos(',' || coalesce(methods, '') || ',', ',recovery_code,') > 0
    """))
    if unused or sessions:
        raise RuntimeError(
            "Recovery retirement blocked: unused recovery codes or active recovery-authenticated "
            "sessions remain. Keep the compatible release until users have a working primary "
            "factor and existing sessions expire. Do not delete codes to bypass this guard."
        )
    op.execute("DELETE FROM two_factor_operations WHERE purpose IN ('recovery', 'enrollment', 'replacement')")
    op.drop_constraint("ck_2fa_purpose", "two_factor_operations", type_="check")
    op.create_check_constraint("ck_2fa_purpose", "two_factor_operations",
                               "purpose IN ('login', 'disable', 'deletion', 'connection', 'email_change', 'email_new')")
    op.drop_table("two_factor_recovery_codes")


def downgrade():
    raise RuntimeError("Recovery-code retirement cannot restore issued codes. Use a compatible backup or forward fix.")
