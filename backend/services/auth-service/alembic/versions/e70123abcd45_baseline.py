"""Current auth schema, squashed at e70123abcd45.

The revision ID is retained so databases already at this revision are untouched.
Older databases must reach e70123abcd45 using the previous migration history
before deploying this baseline. Do not stamp an older schema as current.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "e70123abcd45"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('authentication_throttles',
        sa.Column('key', sa.VARCHAR(length=64), nullable=False),
        sa.Column('count', sa.INTEGER(), nullable=False),
        sa.Column('expires_at', postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('key', name='authentication_throttles_pkey')
    )
    op.create_index('ix_authentication_throttles_expires_at', 'authentication_throttles', ['expires_at'], unique=False)
    op.create_table('deleted_oauth_identities',
        sa.Column('provider', sa.VARCHAR(length=50), nullable=False),
        sa.Column('subject_hash', sa.VARCHAR(length=64), nullable=False),
        sa.Column('deleted_at', postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('expires_at', postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('provider', 'subject_hash', name='deleted_oauth_identities_pkey')
    )
    op.create_table('pending_registrations',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('browser_hash', sa.VARCHAR(length=64), nullable=False),
        sa.Column('email', sa.VARCHAR(length=255), nullable=False),
        sa.Column('username', sa.VARCHAR(length=50), nullable=False),
        sa.Column('first_name', sa.VARCHAR(length=50), nullable=False),
        sa.Column('last_name', sa.VARCHAR(length=50), nullable=False),
        sa.Column('password_hash', sa.VARCHAR(length=255), nullable=False),
        sa.Column('expires_at', postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('code_digest', sa.VARCHAR(length=128), nullable=True),
        sa.Column('code_expires_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('sent_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('generation', sa.INTEGER(), nullable=False),
        sa.Column('attempts', sa.INTEGER(), nullable=False),
        sa.Column('send_count', sa.INTEGER(), nullable=False),
        sa.Column('terms_version', sa.VARCHAR(length=32), nullable=True),
        sa.Column('privacy_version', sa.VARCHAR(length=32), nullable=True),
        sa.Column('policies_accepted_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id', name='pending_registrations_pkey'),
        sa.UniqueConstraint('browser_hash', name='pending_registrations_browser_hash_key')
    )
    op.create_index('ix_pending_registrations_expires_at', 'pending_registrations', ['expires_at'], unique=False)
    op.create_table('users',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('username', sa.VARCHAR(length=50), nullable=False),
        sa.Column('email', sa.VARCHAR(length=255), nullable=False),
        sa.Column('password_hash', sa.VARCHAR(length=255), nullable=True),
        sa.Column('is_verified', sa.BOOLEAN(), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('is_2fa_enabled', sa.BOOLEAN(), server_default=sa.text('false'), nullable=False),
        sa.Column('first_name', sa.VARCHAR(length=50), server_default=sa.text("''::character varying"), nullable=False),
        sa.Column('last_name', sa.VARCHAR(length=50), server_default=sa.text("''::character varying"), nullable=False),
        sa.Column('bio', sa.TEXT(), nullable=True),
        sa.Column('avatar_data', postgresql.BYTEA(), nullable=True),
        sa.Column('avatar_content_type', sa.VARCHAR(length=50), nullable=True),
        sa.Column('two_factor_enabled_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('auth_version', sa.INTEGER(), server_default=sa.text('0'), nullable=False),
        sa.Column('auth_changed_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('two_factor_method', sa.VARCHAR(length=16), nullable=True),
        sa.Column('terms_version', sa.VARCHAR(length=32), nullable=True),
        sa.Column('privacy_version', sa.VARCHAR(length=32), nullable=True),
        sa.Column('policies_accepted_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.CheckConstraint("NOT is_2fa_enabled AND two_factor_method IS NULL OR is_2fa_enabled AND two_factor_method IS NOT NULL AND two_factor_method::text = 'email'::text", name='ck_users_2fa_method'),
        sa.PrimaryKeyConstraint('id', name='users_pkey'),
    )
    op.create_index('ix_users_email', 'users', ['email'], unique=True)
    op.create_index('ix_users_username', 'users', ['username'], unique=True)
    op.create_index('uq_users_email_lower', 'users', [sa.literal_column('lower(email::text)')], unique=True)
    op.create_table('account_deletions',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('browser_hash', sa.VARCHAR(length=64), nullable=False),
        sa.Column('phase', sa.VARCHAR(length=16), nullable=False),
        sa.Column('expires_at', postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('auth_version', sa.INTEGER(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='account_deletions_user_id_fkey', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='account_deletions_pkey'),
        sa.UniqueConstraint('user_id', name='account_deletions_user_id_key')
    )
    op.create_table('oauth_links',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('provider', sa.VARCHAR(length=50), nullable=False),
        sa.Column('provider_user_id', sa.VARCHAR(length=255), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('google_refresh_token', sa.TEXT(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='oauth_links_user_id_fkey', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='oauth_links_pkey'),
        sa.UniqueConstraint('provider', 'provider_user_id', name='uq_oauth_provider_account'),
        sa.UniqueConstraint('user_id', 'provider', name='uq_oauth_user_provider')
    )
    op.create_index('ix_oauth_links_user_id', 'oauth_links', ['user_id'], unique=False)
    op.create_table('oauth_login_attempts',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('browser_hash', sa.VARCHAR(length=64), nullable=False),
        sa.Column('state_hash', sa.VARCHAR(length=64), nullable=False),
        sa.Column('phase', sa.VARCHAR(length=16), nullable=False),
        sa.Column('source', sa.VARCHAR(length=16), nullable=False),
        sa.Column('started_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('expires_at', postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('email', sa.VARCHAR(length=255), nullable=True),
        sa.Column('first_name', sa.VARCHAR(length=50), nullable=True),
        sa.Column('last_name', sa.VARCHAR(length=50), nullable=True),
        sa.Column('picture_url', sa.VARCHAR(length=2048), nullable=True),
        sa.Column('nonce_hash', sa.VARCHAR(length=64), nullable=True),
        sa.Column('code_verifier', sa.VARCHAR(length=128), nullable=True),
        sa.Column('target_user_id', sa.UUID(), nullable=True),
        sa.Column('consent_requested', sa.BOOLEAN(), server_default=sa.text('false'), nullable=False),
        sa.Column('provider_credential', sa.TEXT(), nullable=True),
        sa.Column('provider', sa.VARCHAR(length=50), nullable=False),
        sa.Column('subject', sa.VARCHAR(length=255), nullable=True),
        sa.Column('username_seed', sa.VARCHAR(length=255), nullable=True),
        sa.Column('email_verified', sa.BOOLEAN(), server_default=sa.text('false'), nullable=False),
        sa.Column('auth_version', sa.INTEGER(), nullable=True),
        sa.Column('password_hash', sa.VARCHAR(length=255), nullable=True),
        sa.Column('terms_version', sa.VARCHAR(length=32), nullable=True),
        sa.Column('privacy_version', sa.VARCHAR(length=32), nullable=True),
        sa.Column('policies_accepted_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('avatar_data', postgresql.BYTEA(), nullable=True),
        sa.ForeignKeyConstraint(['target_user_id'], ['users.id'], name='fk_oauth_attempt_target', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='oauth_login_attempts_pkey'),
        sa.UniqueConstraint('browser_hash', name='oauth_login_attempts_browser_hash_key')
    )
    op.create_index('ix_oauth_login_attempts_expires_at', 'oauth_login_attempts', ['expires_at'], unique=False)
    op.create_index('ix_oauth_login_attempts_provider', 'oauth_login_attempts', ['provider'], unique=False)
    op.create_table('password_reset_tokens',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('token_hash', sa.VARCHAR(length=255), nullable=False),
        sa.Column('expires_at', postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('used', sa.BOOLEAN(), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='password_reset_tokens_user_id_fkey', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='password_reset_tokens_pkey')
    )
    op.create_index('ix_password_reset_tokens_token_hash', 'password_reset_tokens', ['token_hash'], unique=True)
    op.create_index('ix_password_reset_tokens_user_id', 'password_reset_tokens', ['user_id'], unique=False)
    op.create_table('refresh_tokens',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('token_hash', sa.VARCHAR(length=255), nullable=False),
        sa.Column('expires_at', postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('revoked', sa.BOOLEAN(), nullable=False),
        sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('family_id', sa.UUID(), nullable=True),
        sa.Column('auth_version', sa.INTEGER(), nullable=True),
        sa.Column('authenticated_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('methods', sa.VARCHAR(length=100), nullable=True),
        sa.Column('absolute_expires_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='refresh_tokens_user_id_fkey', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='refresh_tokens_pkey')
    )
    op.create_index('ix_refresh_tokens_family_id', 'refresh_tokens', ['family_id'], unique=False)
    op.create_index('ix_refresh_tokens_token_hash', 'refresh_tokens', ['token_hash'], unique=True)
    op.create_index('ix_refresh_tokens_user_id', 'refresh_tokens', ['user_id'], unique=False)
    op.create_table('two_factor_operations',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('purpose', sa.VARCHAR(length=16), nullable=False),
        sa.Column('token_hash', sa.VARCHAR(length=64), nullable=False),
        sa.Column('browser_hash', sa.VARCHAR(length=64), nullable=True),
        sa.Column('provider', sa.VARCHAR(length=50), nullable=True),
        sa.Column('provider_subject', sa.VARCHAR(length=255), nullable=True),
        sa.Column('provider_credential', sa.TEXT(), nullable=True),
        sa.Column('auth_version', sa.INTEGER(), nullable=False),
        sa.Column('methods', sa.VARCHAR(length=100), nullable=False),
        sa.Column('authenticated_at', postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('expires_at', postgresql.TIMESTAMP(timezone=True), nullable=False),
        sa.Column('attempts', sa.INTEGER(), nullable=False),
        sa.Column('consumed_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('email_digest', sa.VARCHAR(length=128), nullable=True),
        sa.Column('email_destination', sa.VARCHAR(length=255), nullable=True),
        sa.Column('target_email', sa.VARCHAR(length=255), nullable=True),
        sa.Column('code_expires_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('sent_at', postgresql.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('send_count', sa.INTEGER(), server_default=sa.text('0'), nullable=False),
        sa.Column('code_generation', sa.INTEGER(), server_default=sa.text('0'), nullable=False),
        sa.Column('oauth_link_pending', sa.BOOLEAN(), server_default=sa.text('false'), nullable=False),
        sa.CheckConstraint("purpose IN ('login', 'disable', 'deletion', 'connection', 'email_change', 'email_new', 'enrollment')", name='ck_2fa_purpose'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name='two_factor_operations_user_id_fkey', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='two_factor_operations_pkey'),
        sa.UniqueConstraint('token_hash', name='two_factor_operations_token_hash_key')
    )
    op.create_index('ix_two_factor_operations_expires_at', 'two_factor_operations', ['expires_at'], unique=False)
    op.create_index('ix_two_factor_operations_user_id', 'two_factor_operations', ['user_id'], unique=False)


def downgrade():
    raise RuntimeError("The auth baseline cannot be downgraded. Restore a compatible backup instead.")
