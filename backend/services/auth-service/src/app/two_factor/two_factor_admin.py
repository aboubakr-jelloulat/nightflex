"""Service-local preflight and explicit encryption-key rotation.

Run python -m src.app.two_factor.two_factor_admin [--rotate] with the service configuration.
Never prints keys, secrets, recovery codes, or account identifiers.
"""
import argparse
import asyncio
import pyotp
from sqlalchemy import select

from src.core.infra.database import AsyncSessionLocal
from src.core.two_factor.crypto import decrypt, encrypt, keys
from src.models.profile.user import User


async def run(rotate=False):
    keys()
    checked = 0
    async with AsyncSessionLocal() as session:
        last_id = None
        while True:
            query = select(User.id).order_by(User.id).limit(100)
            if last_id is not None:
                query = query.where(User.id > last_id)
            ids = (await session.scalars(query)).all()
            if not ids:
                break
            for user_id in ids:
                user = await session.scalar(select(User).where(User.id == user_id).with_for_update())
                if user is None:
                    continue
                if user.is_2fa_enabled and (user.two_factor_method not in {"totp", "email"}
                        or (user.two_factor_method == "totp" and not user.two_factor_secret)):
                    raise RuntimeError("An enabled account has inconsistent security state.")
                if user.two_factor_secret:
                    plain = decrypt(user.two_factor_secret)
                    pyotp.TOTP(plain).at(0)
                    checked += 1
                    if rotate:
                        user.two_factor_secret = encrypt(plain)
                await session.commit()
            last_id = ids[-1]
    print(f"Validated {checked} encrypted secrets." + (" Rotation completed." if rotate else ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rotate", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.rotate))
