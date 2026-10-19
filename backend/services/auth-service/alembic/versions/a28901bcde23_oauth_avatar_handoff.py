"""Keep processed provider photos across OAuth account setup."""
from alembic import op
import sqlalchemy as sa

revision = "a28901bcde23"
down_revision = "d50123efa456"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("oauth_login_attempts", sa.Column("avatar_data", sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column("oauth_login_attempts", "avatar_data")
