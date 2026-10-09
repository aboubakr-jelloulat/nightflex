from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.models.account_deletion import AccountDeletion

ACTIVE_DELETION_PHASES = frozenset({"ready", "revoking", "revoked", "deleting"})
REVOCATION_COMPLETE_PHASES = frozenset({"revoked", "deleting"})


async def has_active_deletion(session: AsyncSession, user_id) -> bool:
    return (await session.execute(select(AccountDeletion.id).where(
        AccountDeletion.user_id == user_id,
        AccountDeletion.phase.in_(ACTIVE_DELETION_PHASES),
    ))).first() is not None
