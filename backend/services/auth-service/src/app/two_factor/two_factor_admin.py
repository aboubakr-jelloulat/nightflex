import asyncio
from sqlalchemy import func, or_, select

from src.core.infra.database import AsyncSessionLocal
from src.core.two_factor.crypto import keys
from src.models.profile.user import User


async def run():
    keys()
    async with AsyncSessionLocal() as session:
        invalid = await session.scalar(
            select(func.count())
            .select_from(User)
            .where(
                or_(
                    User.is_2fa_enabled.is_(True)
                    & or_(User.two_factor_method.is_(None), User.two_factor_method != "email"),
                    User.is_2fa_enabled.is_(False) & User.two_factor_method.is_not(None),
                )
            )
        )
        if invalid:
            raise RuntimeError("An account has inconsistent email verification state.")
        checked = await session.scalar(select(func.count()).select_from(User).where(User.is_2fa_enabled.is_(True)))
    print(f"Validated {checked} email two-factor accounts.")


if __name__ == "__main__":
    asyncio.run(run())
