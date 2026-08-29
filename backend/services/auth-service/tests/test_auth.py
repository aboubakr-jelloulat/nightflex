from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.auth import (
    authenticate,
    issue_token_pair,
    register,
    revoke_refresh_token,
)
from src.core.security import decode_access_token, hash_password
from src.models.refresh_token import RefreshToken
from src.models.user import User
from src.schemas.auth import LoginRequest, RegisterRequest


@pytest_asyncio.fixture
async def test_user(db_session: AsyncSession) -> User:
    user = User(
        email="test@example.com",
        username="testuser",
        password_hash=hash_password("Password123!"),
        first_name="Test",
        last_name="User",
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


@pytest.mark.asyncio
class TestRegister:
    async def test_register_creates_user_and_tokens(self, db_session: AsyncSession):
        payload = RegisterRequest(
            email="new@example.com",
            username="newuser",
            first_name="New",
            last_name="User",
            password="Password123!",
        )
        result = await register(db_session, payload)

        assert result.access_token is not None
        assert result.refresh_token is not None
        assert result.token_type == "bearer"

        decoded = decode_access_token(result.access_token)
        assert decoded["sub"] is not None

        from sqlalchemy import select
        stmt = select(User).where(User.id == UUID(decoded["sub"]))
        user = (await db_session.execute(stmt)).scalar_one_or_none()
        assert user is not None
        assert user.email == "new@example.com"
        assert user.username == "newuser"

    async def test_register_stores_refresh_token(self, db_session: AsyncSession):
        payload = RegisterRequest(
            email="token@example.com",
            username="tokenuser",
            first_name="Token",
            last_name="User",
            password="Password123!",
        )
        result = await register(db_session, payload)

        from sqlalchemy import select
        from src.core.security import hash_token
        token_hash = hash_token(result.refresh_token)
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        token_record = (await db_session.execute(stmt)).scalar_one_or_none()
        assert token_record is not None
        assert token_record.revoked is False


@pytest.mark.asyncio
class TestAuthenticate:
    async def test_authenticate_success(self, db_session: AsyncSession, test_user: User):
        payload = LoginRequest(username="testuser", password="Password123!")
        result = await authenticate(db_session, payload)
        assert result is not None
        assert result.id == test_user.id

    async def test_authenticate_wrong_password(self, db_session: AsyncSession, test_user: User):
        payload = LoginRequest(username="testuser", password="WrongPassword1!")
        result = await authenticate(db_session, payload)
        assert result is None

    async def test_authenticate_wrong_username(self, db_session: AsyncSession, test_user: User):
        payload = LoginRequest(username="nonexistent", password="Password123!")
        result = await authenticate(db_session, payload)
        assert result is None

    async def test_authenticate_user_without_password(self, db_session: AsyncSession):
        user = User(
            email="oauth@example.com",
            username="oauthuser",
            password_hash=None,
            first_name="OAuth",
            last_name="User",
        )
        db_session.add(user)
        await db_session.commit()

        payload = LoginRequest(username="oauthuser", password="Password123!")
        result = await authenticate(db_session, payload)
        assert result is None


@pytest.mark.asyncio
class TestRevokeRefreshToken:
    async def test_revoke_success(self, db_session: AsyncSession, test_user: User):
        token_pair = await issue_token_pair(db_session, test_user)
        result = await revoke_refresh_token(db_session, token_pair.refresh_token)
        assert result is True

    async def test_revoke_invalid_token(self, db_session: AsyncSession, test_user: User):
        result = await revoke_refresh_token(db_session, "invalid-token-12345")
        assert result is False

    async def test_revoke_already_revoked(self, db_session: AsyncSession, test_user: User):
        token_pair = await issue_token_pair(db_session, test_user)
        await revoke_refresh_token(db_session, token_pair.refresh_token)
        result = await revoke_refresh_token(db_session, token_pair.refresh_token)
        assert result is False

    async def test_revoke_expired_token(self, db_session: AsyncSession, test_user: User):
        from src.core.security import hash_token
        token_hash = hash_token("expired-token")
        expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        token_record = RefreshToken(
            user_id=test_user.id,
            token_hash=token_hash,
            expires_at=expires_at,
            revoked=False,
        )
        db_session.add(token_record)
        await db_session.commit()

        result = await revoke_refresh_token(db_session, "expired-token")
        assert result is False


@pytest.mark.asyncio
class TestIssueTokenPair:
    async def test_issue_token_pair_returns_tokens(self, db_session: AsyncSession, test_user: User):
        result = await issue_token_pair(db_session, test_user)
        assert result.access_token is not None
        assert result.refresh_token is not None
        assert result.token_type == "bearer"

    async def test_issue_token_pair_creates_refresh_record(self, db_session: AsyncSession, test_user: User):
        from sqlalchemy import select
        from src.core.security import hash_token

        result = await issue_token_pair(db_session, test_user)
        token_hash = hash_token(result.refresh_token)
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        token_record = (await db_session.execute(stmt)).scalar_one_or_none()
        assert token_record is not None
        assert token_record.user_id == test_user.id
        assert token_record.expires_at > datetime.utcnow()
