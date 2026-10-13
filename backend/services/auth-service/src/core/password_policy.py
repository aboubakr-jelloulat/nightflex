"""New-password policy only; existing credentials are verified without these rules."""
import gzip
from pathlib import Path
from typing import Annotated
from pydantic import AfterValidator, Field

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
