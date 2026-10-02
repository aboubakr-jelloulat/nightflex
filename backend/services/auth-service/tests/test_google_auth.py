import asyncio
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.app import google_auth as google, password_reset
from src.core.config import settings
from src.core.database import get_db
from src.core.google_logging import RedactGoogleCallback
from src.core.security import hash_password, hash_token
from src.main import app
from src.models import Base, GoogleLoginAttempt, OAuthLink, PasswordResetToken, RefreshToken, User
from src.routes.google_auth import COOKIE

ORIGIN = "https://nightflex.test"
BASE = "/api/v1/auth/google"
IDENTITY = {"google_sub": "google-user-123", "email": "google@example.com", "first_name": "Google", "last_name": "User"}
PROFILE = {"username": "googleuser", "first_name": "Google", "last_name": "User"}


@pytest_asyncio.fixture
async def flow(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-secret")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", ORIGIN + BASE + "/callback")
    monkeypatch.setattr(settings, "FRONTEND_URL", ORIGIN)
    monkeypatch.setattr(settings, "jwt_secret_key_local_env", "test-only-jwt-key-at-least-thirty-two-bytes")
    exchange = AsyncMock(return_value=IDENTITY.copy())
    monkeypatch.setattr(google, "exchange_identity", exchange)
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path}/auth.db")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def database():
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = database
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as client:
        yield SimpleNamespace(client=client, sessions=sessions, exchange=exchange)
    app.dependency_overrides.clear()
    await engine.dispose()


async def start(client, source="login"):
    response = await client.get(BASE + "/start", params={"source": source})
    assert response.status_code == 303
    return response, parse_qs(urlsplit(response.headers["location"]).query)


async def authorize(client, source="login"):
    _, query = await start(client, source)
    response = await client.get(BASE + "/callback", params={"state": query["state"][0], "code": "one-use-code"})
    return response, query


async def headers(client):
    response = await client.get(BASE + "/session")
    assert response.status_code == 200
    return {"Origin": ORIGIN, "X-Google-CSRF": response.json()["csrf_token"]}


async def add_user(flow, *, linked=False, password=True, email=IDENTITY["email"], two_factor=False):
    async with flow.sessions() as session:
        user = User(username="existinguser", email=email, first_name="Existing", last_name="User",
                    password_hash=hash_password("ExistingPass@123") if password else None, is_2fa_enabled=two_factor)
        session.add(user)
        await session.flush()
        if linked:
            session.add(OAuthLink(user_id=user.id, provider="google", provider_user_id=IDENTITY["google_sub"]))
        await session.commit()
        return user.id


@pytest.mark.asyncio
async def test_unconfigured_and_bad_redirect_are_unavailable(flow, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "")
    assert (await flow.client.get(BASE + "/config")).json() == {"enabled": False}
    assert (await flow.client.get(BASE + "/start")).status_code == 503
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-secret")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", "https://other.test/callback")
    assert (await flow.client.get(BASE + "/config")).json() == {"enabled": False}


@pytest.mark.asyncio
async def test_start_binds_browser_and_uses_minimal_scopes_pkce_no_store(flow):
    response, query = await start(flow.client)
    assert query["scope"] == ["openid email profile"]
    assert query["response_type"] == ["code"]
    assert query["code_challenge_method"] == ["S256"]
    assert "client_secret" not in query and "access_type" not in query
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "Secure" in response.headers["set-cookie"]
    assert "SameSite=lax" in response.headers["set-cookie"]
    assert response.headers["cache-control"] == "no-store"
    async with flow.sessions() as session:
        attempt = (await session.execute(select(GoogleLoginAttempt))).scalar_one()
        assert attempt.state_hash == hash_token(query["state"][0])
        assert attempt.nonce_hash == hash_token(query["nonce"][0])
        assert attempt.browser_hash != flow.client.cookies.get(COOKIE)


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["wrong_state", "missing_cookie", "expired"])
async def test_invalid_callback_cannot_exchange_identity(flow, case):
    _, query = await start(flow.client)
    state = query["state"][0]
    if case == "wrong_state": state = "different-state"
    if case == "missing_cookie": flow.client.cookies.clear()
    if case == "expired":
        async with flow.sessions() as session:
            await session.execute(update(GoogleLoginAttempt).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
            await session.commit()
    response = await flow.client.get(BASE + "/callback", params={"state": state, "code": "secret-code"})
    assert "google_error=expired" in response.headers["location"]
    flow.exchange.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("error", ["access_denied", "server_error"])
async def test_cancel_or_provider_error_returns_to_original_page(flow, error):
    _, query = await start(flow.client, "register")
    response = await flow.client.get(BASE + "/callback", params={"state": query["state"][0], "error": error})
    assert response.headers["location"].startswith(ORIGIN + "/register?google_error=")
    flow.exchange.assert_not_awaited()
    assert flow.client.cookies.get(COOKIE) is None


@pytest.mark.asyncio
async def test_new_user_registration_is_atomic_and_uses_verified_identity(flow):
    response, _ = await authorize(flow.client, "register")
    assert response.headers["location"] == ORIGIN + "/auth/google/complete"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert (await flow.client.get(BASE + "/session")).json()["status"] == "registration"
    async with flow.sessions() as session:
        assert (await session.execute(select(User))).first() is None
        assert (await session.execute(select(RefreshToken))).first() is None
    request_headers = await headers(flow.client)
    assert (await flow.client.post(BASE + "/register", json={**PROFILE, "email": "attacker@example.com"}, headers=request_headers)).status_code == 422
    response = await flow.client.post(BASE + "/register", json=PROFILE, headers=request_headers)
    assert response.status_code == 201
    assert response.json()["access_token"] and response.json()["refresh_token"]
    assert flow.client.cookies.get(COOKIE) is None
    async with flow.sessions() as session:
        user = (await session.execute(select(User))).scalar_one()
        link = (await session.execute(select(OAuthLink))).scalar_one()
        assert user.email == IDENTITY["email"] and user.password_hash is None and user.is_verified
        assert link.provider == "google" and link.provider_user_id == IDENTITY["google_sub"]
        assert link.user_id == user.id
        assert (await session.execute(select(GoogleLoginAttempt))).first() is None
    assert (await flow.client.post(BASE + "/register", json=PROFILE, headers=request_headers)).status_code in (400, 403)


@pytest.mark.asyncio
async def test_existing_email_is_not_automatically_linked(flow):
    await add_user(flow, email="GOOGLE@example.com")
    response, _ = await authorize(flow.client)
    assert "google_error=account_exists" in response.headers["location"]
    async with flow.sessions() as session:
        assert (await session.execute(select(OAuthLink))).first() is None
        assert (await session.execute(select(RefreshToken))).first() is None


@pytest.mark.asyncio
async def test_returning_user_uses_sub_even_when_google_email_changes(flow):
    user_id = await add_user(flow, linked=True, email="original@example.com", password=False)
    await authorize(flow.client)
    assert (await flow.client.get(BASE + "/session")).json()["status"] == "login"
    request_headers = await headers(flow.client)
    response = await flow.client.post(BASE + "/finish", headers=request_headers)
    assert response.status_code == 200
    async with flow.sessions() as session:
        assert (await session.get(User, user_id)).email == "original@example.com"
    assert (await flow.client.post(BASE + "/finish", headers=request_headers)).status_code in (400, 403)


@pytest.mark.asyncio
async def test_callbacks_cannot_be_replayed(flow):
    _, query = await authorize(flow.client)
    response = await flow.client.get(BASE + "/callback", params={"state": query["state"][0], "code": "one-use-code"})
    assert "google_error=expired" in response.headers["location"]
    assert flow.exchange.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("origin,csrf", [("https://attacker.test", "correct"), (ORIGIN, "wrong"), (None, "correct")])
async def test_post_handoff_requires_origin_and_csrf(flow, origin, csrf):
    await authorize(flow.client)
    request_headers = await headers(flow.client)
    if origin is None: request_headers.pop("Origin")
    else: request_headers["Origin"] = origin
    if csrf == "wrong": request_headers["X-Google-CSRF"] = csrf
    assert (await flow.client.post(BASE + "/register", json=PROFILE, headers=request_headers)).status_code == 403


@pytest.mark.asyncio
async def test_username_conflict_can_be_corrected_without_new_google_login(flow):
    await add_user(flow, email="other@example.com")
    await authorize(flow.client)
    request_headers = await headers(flow.client)
    response = await flow.client.post(BASE + "/register", json={**PROFILE, "username": "existinguser"}, headers=request_headers)
    assert response.status_code == 409
    assert (await flow.client.post(BASE + "/register", json=PROFILE, headers=request_headers)).status_code == 201


@pytest.mark.asyncio
async def test_expired_handoff_does_not_create_user(flow):
    await authorize(flow.client)
    request_headers = await headers(flow.client)
    async with flow.sessions() as session:
        await session.execute(update(GoogleLoginAttempt).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        await session.commit()
    assert (await flow.client.post(BASE + "/register", json=PROFILE, headers=request_headers)).status_code == 400


@pytest.mark.asyncio
async def test_google_does_not_bypass_two_factor_flag(flow):
    await add_user(flow, linked=True, two_factor=True)
    response, _ = await authorize(flow.client)
    assert "google_error=verification_required" in response.headers["location"]


@pytest.mark.asyncio
async def test_google_only_accounts_cannot_gain_password_or_change_email(flow, monkeypatch):
    user_id = await add_user(flow, linked=True, password=False)
    send = AsyncMock()
    monkeypatch.setattr(password_reset, "send_password_reset_email", send)
    async with flow.sessions() as session:
        await password_reset.create_password_reset_token(session, IDENTITY["email"])
        send.assert_not_awaited()
        # Even a previously-issued reset token cannot establish a local password.
        session.add(PasswordResetToken(user_id=user_id, token_hash=hash_token("old-reset"), expires_at=datetime.now(timezone.utc)+timedelta(minutes=5)))
        await session.commit()
        assert not await password_reset.reset_password(session, "old-reset", "Password@123")
    await authorize(flow.client)
    tokens = (await flow.client.post(BASE + "/finish", headers=await headers(flow.client))).json()
    response = await flow.client.put('/api/v1/profile', headers={"Authorization": "Bearer " + tokens['access_token']}, json={"email": "changed@example.com"})
    assert response.status_code == 400
    assert "Email changes are not available" in response.json()["detail"]


@pytest.mark.asyncio
async def test_password_auth_still_works(flow):
    response = await flow.client.post('/api/v1/auth/register', json={**PROFILE, 'email':'password@example.com', 'password':'Password@123'})
    assert response.status_code == 201
    response = await flow.client.post('/api/v1/auth/login', json={'username':PROFILE['username'], 'password':'Password@123'})
    assert response.status_code == 200
    refresh = response.json()['refresh_token']
    assert (await flow.client.post('/api/v1/auth/refresh', json={'refresh_token':refresh})).status_code == 200
    assert (await flow.client.post('/api/v1/auth/logout', json={'refresh_token':refresh})).status_code == 204


def test_callback_access_log_does_not_include_codes():
    record = logging.LogRecord('uvicorn.access', logging.INFO, '', 0, '%s - "%s %s HTTP/%s" %d', ('client', 'GET', BASE+'/callback?code=secret&state=secret', '1.1', 303), None)
    assert RedactGoogleCallback().filter(record)
    assert 'secret' not in record.getMessage()
