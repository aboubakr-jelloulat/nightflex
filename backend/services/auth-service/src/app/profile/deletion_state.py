from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.shared.clock import now, utc
from src.models.profile.delete_account import AccountDeletion

ACTIVE_DELETION_PHASES = frozenset({"ready", "revoking", "revoked", "deleting"})
IRREVERSIBLE_DELETION_PHASES = frozenset({"revoking", "revoked", "deleting"})
REVOCATION_COMPLETE_PHASES = frozenset({"revoked", "deleting"})


def is_active_deletion(job) -> bool:
    return bool(
        job and (job.phase in IRREVERSIBLE_DELETION_PHASES or (job.phase == "ready" and utc(job.expires_at) > now()))
    )


async def has_active_deletion(session: AsyncSession, user_id) -> bool:
    return bool(
        await session.scalar(
            select(AccountDeletion.id).where(
                AccountDeletion.user_id == user_id,
                or_(
                    AccountDeletion.phase.in_(IRREVERSIBLE_DELETION_PHASES),
                    and_(AccountDeletion.phase == "ready", AccountDeletion.expires_at > now()),
                ),
            )
        )
    )
