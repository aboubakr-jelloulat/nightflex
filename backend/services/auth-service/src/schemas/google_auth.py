from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GoogleRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z][a-zA-Z0-9_]*$")
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(min_length=1, max_length=50)

    @field_validator("first_name", "last_name")
    @classmethod
    def reject_control_characters(cls, value: str) -> str:
        if any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValueError("name contains invalid characters")
        return value


class GoogleSession(BaseModel):
    status: Literal["login", "registration"]
    csrf_token: str
    first_name: str = ""
    last_name: str = ""
