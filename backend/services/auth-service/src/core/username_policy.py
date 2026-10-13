import re
from typing import Annotated

from pydantic import AfterValidator, Field


def validate_username(value: str) -> str:
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", value):
        raise ValueError(
            "username must start with a letter and contain only letters, digits, and underscores"
        )
    return value


Username = Annotated[str, Field(min_length=3, max_length=50), AfterValidator(validate_username)]
