"""Mark password-confirmed provider links awaiting second-factor verification."""
from alembic import op
import sqlalchemy as sa

revision = "f16789abc012"
down_revision = "e05678fab901"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("two_factor_operations", sa.Column("oauth_link_pending", sa.Boolean(),
                                                   nullable=False, server_default=sa.false()))


def downgrade():
    # Do not let pending linking challenges become ordinary login challenges.
    op.execute("DELETE FROM two_factor_operations WHERE oauth_link_pending")
    op.drop_column("two_factor_operations", "oauth_link_pending")
