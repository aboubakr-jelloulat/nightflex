"""create social schema baseline

Revision ID: 0001_social_baseline
Revises:
Create Date: 2026-09-30

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "0001_social_baseline"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "watch_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("public.gen_random_uuid()"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tmdb_id", sa.Integer(), nullable=False),
        sa.Column("movie_title", sa.String(), nullable=True),
        sa.Column("movie_poster_path", sa.String(), nullable=True),
        sa.Column("magnet_uri", sa.Text(), nullable=True),
        sa.Column("torrent_url", sa.Text(), nullable=True),
        sa.Column("progress_seconds", sa.Integer(), server_default="0", nullable=False),
        sa.Column("movie_duration_seconds", sa.Integer(), nullable=False),
        sa.Column("completed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("last_watched_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "tmdb_id", name="uq_watch_history_user_movie"),
        schema="social",
    )
    op.create_index("idx_watch_history_user_id", "watch_history", ["user_id"], schema="social")

    op.create_table(
        "comments",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("public.gen_random_uuid()"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("username", sa.String(), nullable=False),
        sa.Column("tmdb_id", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        schema="social",
    )
    op.create_index("idx_comments_tmdb_id", "comments", ["tmdb_id"], schema="social")
    op.create_index("idx_comments_user_id", "comments", ["user_id"], schema="social")

    op.create_table(
        "saved_movies",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("public.gen_random_uuid()"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tmdb_id", sa.Integer(), nullable=False),
        sa.Column("movie_title", sa.String(), nullable=True),
        sa.Column("movie_poster_path", sa.String(), nullable=True),
        sa.Column("magnet_uri", sa.Text(), nullable=True),
        sa.Column("torrent_url", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "tmdb_id", name="uq_saved_movies_user_tmdb"),
        schema="social",
    )
    op.create_index("idx_saved_movies_user_id", "saved_movies", ["user_id"], schema="social")

    op.execute(
        """
        CREATE FUNCTION social.set_updated_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_comments_updated_at
        BEFORE UPDATE ON social.comments
        FOR EACH ROW
        EXECUTE FUNCTION social.set_updated_at();
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP TRIGGER trg_comments_updated_at ON social.comments")
    op.execute("DROP FUNCTION social.set_updated_at()")
    op.drop_index("idx_saved_movies_user_id", table_name="saved_movies", schema="social")
    op.drop_table("saved_movies", schema="social")
    op.drop_index("idx_comments_user_id", table_name="comments", schema="social")
    op.drop_index("idx_comments_tmdb_id", table_name="comments", schema="social")
    op.drop_table("comments", schema="social")
    op.drop_index("idx_watch_history_user_id", table_name="watch_history", schema="social")
    op.drop_table("watch_history", schema="social")
