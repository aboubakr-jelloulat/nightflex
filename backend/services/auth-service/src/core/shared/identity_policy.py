"""Shared name and username rules for registration and profile updates."""
import re
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, Field

def normalize_name(value):
    if not isinstance(value, str):
        return value  # Let Pydantic report the type error.
    if re.search(r"[\x00-\x1f\x7f-\x9f]", value):
        raise ValueError("Names must not contain control characters.")
    # Same surrounding whitespace set as JavaScript trim (without controls).
    return value.strip(" \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff")


Name = Annotated[str, BeforeValidator(normalize_name), Field(min_length=1, max_length=50)]


def validate_username(value: str) -> str:
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", value):
        raise ValueError(
            "username must start with a letter and contain only letters, digits, and underscores"
        )
    return value


Username = Annotated[str, Field(min_length=3, max_length=50), AfterValidator(validate_username)]
