"""Link an authenticated provider identity only after proving account ownership."""
from src.core.shared.rate_limit import quota
import asyncio

from fastapi import HTTPException
from sqlalchemy import or_, select

from src.app.two_factor import two_factor
from src.core.config import settings
from src.core.auth.passwords import verify_password
from src.models.oauth.oauth_link import OAuthLink


async def check_connection(session, user, provider, subject):
    links = (await session.scalars(select(OAuthLink).where(
        OAuthLink.provider == provider,
        or_(OAuthLink.user_id == user.id, OAuthLink.provider_user_id == subject),
    ))).all()
    if links:
        raise HTTPException(409, "The provider connection changed or already exists. Please restart sign-in.")


async def verify_password_for_link(session, user, attempt, password):
    if user.password_hash is None:
        raise HTTPException(409, "Use your existing sign-in method or password recovery before connecting this provider.")
    attempt_key = "oauth-link:" + str(attempt.id)
    await quota(session, attempt_key, settings.TWO_FACTOR_MAX_ATTEMPTS, charge=False)
    await quota(session, "failure:" + str(user.id), settings.TWO_FACTOR_ACCOUNT_LIMIT, charge=False)
    if not password or not await asyncio.to_thread(verify_password, password, user.password_hash):
        await quota(session, attempt_key, settings.TWO_FACTOR_MAX_ATTEMPTS)
        await two_factor.failed(session, user)


async def save_connection(session, user, provider, subject, credential):
    # Caller holds the account lock. Unique constraints also protect races
    # involving the same provider identity and two different accounts.
    from src.app.oauth.registry import PROVIDERS
    if provider not in PROVIDERS or not subject:
        raise HTTPException(409, "Invalid provider connection. Please restart sign-in.")
    await check_connection(session, user, provider, subject)
    adapter = PROVIDERS[provider]
    if adapter.retains_credential and not credential:
        raise HTTPException(409, "Provider connection setup is incomplete. Please restart sign-in.")
    link = OAuthLink(user_id=user.id, provider=provider, provider_user_id=subject)
    adapter.store_credential(link, credential)
    session.add(link)
    await session.flush()
    return link
