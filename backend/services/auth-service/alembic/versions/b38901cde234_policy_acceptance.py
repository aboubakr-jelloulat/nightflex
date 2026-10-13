"""Record explicit policy acceptance without claiming existing users accepted."""
from alembic import op
import sqlalchemy as sa

revision = "b38901cde234"
down_revision = "a27890bcd123"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("users", "pending_registrations"):
        op.add_column(table, sa.Column("terms_version", sa.String(32), nullable=True))
        op.add_column(table, sa.Column("privacy_version", sa.String(32), nullable=True))
        op.add_column(table, sa.Column("policies_accepted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    for table in ("pending_registrations", "users"):
        for column in ("policies_accepted_at", "privacy_version", "terms_version"):
            op.drop_column(table, column)
