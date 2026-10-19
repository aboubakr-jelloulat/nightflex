"""Password hashing and new-password policy; existing credentials keep their original rules."""
import gzip
from pathlib import Path
from secrets import token_urlsafe
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from pydantic import AfterValidator, Field

from src.core.config import settings

_password_hasher = PasswordHasher(
    time_cost=settings.ARGON2_TIME_COST,
    memory_cost=settings.ARGON2_MEMORY_COST,
    parallelism=settings.ARGON2_PARALLELISM,
    hash_len=settings.ARGON2_HASH_LEN,
)


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


# One process-local hash: unknown users perform the same expensive verification step.
DUMMY_PASSWORD_HASH = hash_password(token_urlsafe(48))


def password_needs_rehash(password_hash: str) -> bool:
    return _password_hasher.check_needs_rehash(password_hash)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128

with gzip.open(Path(__file__).with_name("password_data") / "common-passwords.txt.gz", "rt", encoding="utf-8") as source:
    _COMMON_PASSWORDS = frozenset(line.strip().casefold() for line in source)
_CONTEXT_PASSWORDS = frozenset({
    "nightflexpassword", "nightflexpassword!", "nightflexpassword123", "nightflexpassword123!",
    "nightflex123456789", "nightflex123456789!", "nightflexnightflex", "nightflexnightflex!",
})


def validate_new_password(value: str) -> str:
    if len(value) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if len(value) > MAX_PASSWORD_LENGTH:
        raise ValueError("Password must be 128 characters or fewer.")
    # Comparison only: never alter the password that is hashed or verified.
    candidate = value.strip().casefold()
    if not candidate or candidate in _COMMON_PASSWORDS or candidate in _CONTEXT_PASSWORDS:
        raise ValueError("This password is too common. Choose a less predictable passphrase.")
    return value


NewPassword = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH),
                        AfterValidator(validate_new_password)]
