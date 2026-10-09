import re
from typing import Annotated
from pydantic import AfterValidator, Field

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128


def validate_new_password(v: str) -> str:
    if len(v) < MIN_PASSWORD_LENGTH:
        raise ValueError("Password must be at least 8 characters.")
    if len(v) > MAX_PASSWORD_LENGTH:
        raise ValueError("Password must be 128 characters or fewer.")
    if not re.search(r"[A-Z]", v):
        raise ValueError("password must contain at least one uppercase letter")
    if not re.search(r"[a-z]", v):
        raise ValueError("password must contain at least one lowercase letter")
    if not re.search(r"\d", v):
        raise ValueError("password must contain at least one digit")
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", v):
        raise ValueError("password must contain at least one special character")
    return v


NewPassword = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH),
                        AfterValidator(validate_new_password)]
