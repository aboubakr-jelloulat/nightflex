from pydantic import BaseModel, ConfigDict, Field, field_validator
from src.core.shared.identity_policy import Username
from src.core.shared.identity_policy import Name
from src.schemas.auth.auth import UserResponse


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    first_name: Name | None = None
    last_name: Name | None = None
    bio: str | None = Field(default=None, max_length=2000)
    username: Username | None = None

    @field_validator("bio")
    @classmethod
    def bio_has_no_nul(cls, value):
        if value is not None and "\x00" in value:
            raise ValueError("Bio must not contain a null character.")
        return value

    @field_validator("first_name", "last_name", "username", mode="before")
    @classmethod
    def supplied_fields_are_not_null(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value


class ProfileResponse(UserResponse):
    email_change_unavailable_reason: str | None = None
