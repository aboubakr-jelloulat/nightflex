from alembic import op
import sqlalchemy as sa

revision = "c81245def901"
down_revision = "f60234bcde56"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("account_deletions", sa.Column("worker_id", sa.String(36), nullable=True))
    op.add_column("account_deletions", sa.Column("worker_expires_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("account_deletions", "worker_expires_at")
    op.drop_column("account_deletions", "worker_id")
