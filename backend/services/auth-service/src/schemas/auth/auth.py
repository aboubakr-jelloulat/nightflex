from src.schemas.legal import PolicyAcceptance
from src.core.shared.identity_policy import Username
from src.core.shared.identity_policy import Name
from datetime import datetime
from uuid import UUID

from src.core.auth.passwords import NewPassword

from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator
from email_validator import validate_email, EmailNotValidError


class RegisterRequest(PolicyAcceptance):
    email: EmailStr
    username: Username
    first_name: Name
    last_name: Name
    password: NewPassword


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetTokenRequest(BaseModel):
    token: str = Field(min_length=1, max_length=255)


class ResetPasswordRequest(ResetTokenRequest):
    password: NewPassword


class MessageResponse(BaseModel):
    detail: str


class ForgotPasswordResponse(MessageResponse):
    resend_after: int


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=255)

    @field_validator("identifier", mode="before")
    @classmethod
    def normalize_identifier(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if "@" in value:
                try:
                    return validate_email(value, check_deliverability=False).normalized.lower()
                except EmailNotValidError:
                    return value.lower()
            return value
        return value

    password: str = Field(max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    email: EmailStr
    is_verified: bool
    first_name: str
    last_name: str
    bio: str | None
    has_avatar: bool
    avatar_url: str | None = None
    created_at: datetime
    updated_at: datetime


class PublicProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    username: str
    first_name: str
    last_name: str
    bio: str | None
    has_avatar: bool
    avatar_url: str | None = None


class ErrorResponse(BaseModel):
    detail: str
