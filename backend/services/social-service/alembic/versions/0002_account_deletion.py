"""Prevent late requests from recreating data after account deletion."""
from alembic import op
import sqlalchemy as sa
revision = "0002_account_deletion"
down_revision = "0001_social_baseline"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("deleted_accounts", sa.Column("user_id", sa.Uuid(), primary_key=True), schema="social")
    op.execute("""
        CREATE FUNCTION social.reject_deleted_account() RETURNS TRIGGER AS $$
        BEGIN
            PERFORM pg_advisory_xact_lock(hashtextextended(NEW.user_id::text, 0));
            IF EXISTS (SELECT 1 FROM social.deleted_accounts WHERE user_id = NEW.user_id) THEN
                RAISE EXCEPTION 'Account deleted' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    for table in ("comments", "saved_movies", "watch_history"):
        op.execute(f"CREATE TRIGGER reject_deleted_account BEFORE INSERT OR UPDATE ON social.{table} FOR EACH ROW EXECUTE FUNCTION social.reject_deleted_account()")


def downgrade():
    for table in ("comments", "saved_movies", "watch_history"):
        op.execute(f"DROP TRIGGER reject_deleted_account ON social.{table}")
    op.execute("DROP FUNCTION social.reject_deleted_account()")
    op.drop_table("deleted_accounts", schema="social")
