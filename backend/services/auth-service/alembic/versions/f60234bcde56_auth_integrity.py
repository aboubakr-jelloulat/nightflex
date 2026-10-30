"""Enforce counters, deletion states, and complete refresh-session metadata."""
from alembic import op

revision = "f60234bcde56"
down_revision = "e70123abcd45"
branch_labels = None
depends_on = None

CHECKS = (
    ("pending_registrations", "ck_registration_counters", "generation >= 0 AND attempts >= 0 AND send_count >= 0"),
    ("two_factor_operations", "ck_2fa_counters", "attempts >= 0 AND send_count >= 0 AND code_generation >= 0"),
    ("authentication_throttles", "ck_throttle_count", "count >= 0"),
    ("account_deletions", "ck_deletion_phase", "phase IN ('ready', 'revoking', 'revoked', 'deleting', 'blocked')"),
)
REQUIRED_REFRESH_FIELDS = ("family_id", "auth_version", "authenticated_at", "methods", "absolute_expires_at")


def upgrade():
    # No guessed authentication metadata or silent data repair: PostgreSQL checks
    # existing rows and rolls back this migration if incompatible rows are found.
    for table, name, condition in CHECKS:
        op.create_check_constraint(name, table, condition)
    for column in REQUIRED_REFRESH_FIELDS:
        op.alter_column("refresh_tokens", column, nullable=False)


def downgrade():
    for column in reversed(REQUIRED_REFRESH_FIELDS):
        op.alter_column("refresh_tokens", column, nullable=True)
    for table, name, _ in reversed(CHECKS):
        op.drop_constraint(name, table, type_="check")
