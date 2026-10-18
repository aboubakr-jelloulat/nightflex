"""Policy acceptance gates account creation, not returning-user authentication.

Runs against an isolated SQLite database; email and session issuance are stubbed.
"""
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

os.environ.setdefault("POSTGRES_PASSWORD_LOCAL_ENV", "policy-test-only")
os.environ.setdefault("JWT_SECRET_KEY_LOCAL_ENV", "policy-test-secret-" * 3)

import pytest
import pytest_asyncio
from fastapi import HTTPException, Request, Response
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from src.models.registry import Base, User, OAuthLink, OAuthLoginAttempt
from src.models.auth.pending_registration import PendingRegistration
from src.schemas.auth.auth import RegisterRequest
from src.schemas.oauth.oauth import OAuthFinish
from src.schemas.legal import TERMS_VERSION, PRIVACY_VERSION, require_policy_acceptance
from src.app.auth import register as registration
from src.app.oauth import flow
from src.core.shared.tokens import hash_token
from src.core.browser import browser_security

ACCEPTANCE = dict(policies_accepted=True, terms_version=TERMS_VERSION, privacy_version=PRIVACY_VERSION)
DETAILS = dict(email="reader@example.com", username="reader", first_name="Policy", last_name="Reader", password="An unusual cinema passphrase 742!")

@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        yield session
    await engine.dispose()

@pytest.mark.parametrize("acceptance", [{}, {**ACCEPTANCE, "policies_accepted": False}, {**ACCEPTANCE, "terms_version": "old"}, {**ACCEPTANCE, "privacy_version": "old"}])
@pytest.mark.asyncio
async def test_email_registration_rejects_missing_false_or_stale_acceptance(acceptance):
    # Rejection occurs before SMTP, hashing, or database access.
    with pytest.raises(HTTPException) as error:
        await registration.start(None, RegisterRequest(**DETAILS, **acceptance), None)
    assert error.value.status_code == 400

@pytest.mark.parametrize("value", ["true", "false", 1, None])
def test_acceptance_must_be_a_real_boolean(value):
    with pytest.raises(ValidationError):
        OAuthFinish(**{**ACCEPTANCE, "policies_accepted": value})

@pytest.mark.asyncio
async def test_email_acceptance_survives_verification(db, monkeypatch):
    monkeypatch.setattr(registration.email_codes, "available", lambda: None)
    monkeypatch.setattr(registration, "quota", AsyncMock())
    monkeypatch.setattr(registration.signup_codes, "send", AsyncMock(return_value=True))
    attempt, browser = await registration.start(db, RegisterRequest(**DETAILS, **ACCEPTANCE), SimpleNamespace(cookies={}))
    accepted_at = attempt.policies_accepted_at
    assert accepted_at is not None
    assert attempt.terms_version == TERMS_VERSION
    attempt.code_digest = "test:correct"
    attempt.code_expires_at = datetime.now(timezone.utc) + timedelta(minutes=5)
    monkeypatch.setattr(registration, "pending", AsyncMock(return_value=attempt))
    monkeypatch.setattr(registration.signup_codes, "code_digest", lambda *args, **kwargs: "test:correct")
    monkeypatch.setattr(registration.signup_codes, "quota", AsyncMock())
    monkeypatch.setattr(registration, "issue_token_pair", AsyncMock(return_value="issued"))
    assert await registration.verify(db, None, "123456") == "issued"
    user = await db.scalar(select(User))
    assert user.terms_version == TERMS_VERSION
    assert user.privacy_version == PRIVACY_VERSION
    assert user.policies_accepted_at.replace(tzinfo=None) == accepted_at.replace(tzinfo=None)
    assert await db.scalar(select(PendingRegistration)) is None

@pytest.mark.asyncio
async def test_legacy_pending_registration_cannot_bypass_acceptance(monkeypatch):
    monkeypatch.setattr(registration, "pending", AsyncMock(return_value=SimpleNamespace(policies_accepted_at=None)))
    with pytest.raises(HTTPException) as error:
        await registration.verify(None, None, "123456")
    assert error.value.status_code == 400

class Provider:
    def __init__(self, key):
        self.key = key
        self.label = key
        self.path = f"/api/v1/auth/{key}"
        self.cookie = f"nightflex_{key}_flow"
        self.retains_credential = False
    def configured(self): return True
    def allowed_origin(self, value): return value == "http://localhost:3000"
    def allowed_picture_url(self, value): return None
    def store_credential(self, link, value): pass

@pytest.mark.parametrize("provider_key", ["google", "facebook", "42"])
@pytest.mark.parametrize("scenario", ["missing", "false", "stale", "accepted", "returning"])
@pytest.mark.asyncio
async def test_all_provider_completion_paths(db, monkeypatch, provider_key, scenario):
    provider = Provider(provider_key)
    browser = "policy-browser-token-1234567890123456"
    at = datetime.now(timezone.utc)
    attempt = OAuthLoginAttempt(provider=provider_key, browser_hash=hash_token(browser), state_hash="s"*64,
        phase="ready", source="register", subject="provider-reader", email="reader@example.com",
        first_name="Policy", last_name="Reader", email_verified=True, started_at=at,
        expires_at=at+timedelta(minutes=10))
    if scenario == "returning":
        user = User(email="reader@example.com", username="reader", first_name="Policy", last_name="Reader", password_hash="existing-hash")
        db.add(user)
        await db.flush()
        db.add(OAuthLink(user_id=user.id, provider=provider_key, provider_user_id=attempt.subject))
        attempt.auth_version = user.auth_version
    db.add(attempt)
    await db.commit()
    monkeypatch.setattr(flow, "quota", AsyncMock())
    monkeypatch.setattr(flow.two_factor, "complete_primary", AsyncMock(return_value={"access_token": "test-session"}))
    monkeypatch.setattr(flow.two_factor, "commit", lambda session: session.commit())
    request = Request({"type": "http", "method": "POST", "path": provider.path+"/finish", "headers": [
        (b"origin", b"http://localhost:3000"),
        (b"cookie", f"{provider.cookie}={browser}".encode()),
        (f"x-{provider_key}-csrf".encode(), browser_security.csrf_token(provider_key, browser).encode())]})
    endpoint = next(route.endpoint for route in flow.build_router(provider).routes if route.path.endswith('/finish'))
    payload = None if scenario == "returning" else OAuthFinish(password=DETAILS['password'], password_confirm=DETAILS['password'],
        **({} if scenario == "missing" else {**ACCEPTANCE, **({"policies_accepted": False} if scenario == "false" else {"terms_version": "old"} if scenario == "stale" else {})}))
    if scenario in {"missing", "false", "stale"}:
        with pytest.raises(HTTPException) as error:
            await endpoint(request, Response(), payload, db)
        assert error.value.status_code == 400
        assert await db.scalar(select(User)) is None
        assert await db.scalar(select(OAuthLoginAttempt)) is not None
    else:
        assert await endpoint(request, Response(), payload, db) == {"access_token": "test-session"}
        user = await db.scalar(select(User))
        if scenario == "accepted":
            assert user.terms_version == TERMS_VERSION
            assert user.privacy_version == PRIVACY_VERSION
            assert user.policies_accepted_at is not None
        else:
            assert user.policies_accepted_at is None  # Never backfill consent for existing accounts.
        assert await db.scalar(select(OAuthLoginAttempt)) is None


def test_migration_preserves_existing_accounts_without_fabricating_acceptance():
    import importlib.util
    from pathlib import Path
    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    path = Path(__file__).parents[1] / 'alembic/versions/b38901cde234_policy_acceptance.py'
    spec = importlib.util.spec_from_file_location('policy_migration', path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = sa.create_engine('sqlite://')
    with engine.begin() as connection:
        for table in ('users', 'pending_registrations'):
            connection.execute(sa.text(f'CREATE TABLE {table} (id INTEGER PRIMARY KEY)'))
            connection.execute(sa.text(f'INSERT INTO {table} (id) VALUES (1)'))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
            for table in ('users', 'pending_registrations'):
                row = connection.execute(sa.text(f'SELECT terms_version, privacy_version, policies_accepted_at FROM {table}')).one()
                assert tuple(row) == (None, None, None)
            migration.downgrade()
        assert [column['name'] for column in sa.inspect(connection).get_columns('users')] == ['id']
    engine.dispose()
