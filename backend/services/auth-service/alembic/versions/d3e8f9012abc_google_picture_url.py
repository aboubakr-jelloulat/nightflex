"""Keep the verified Google picture URL until automatic account creation."""
from alembic import op
import sqlalchemy as sa

revision = "d3e8f9012abc"
down_revision = "c2d7e8f901ab"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("google_login_attempts", sa.Column("picture_url", sa.String(2048), nullable=True))


def downgrade():
    op.drop_column("google_login_attempts", "picture_url")
