from src.schemas.legal import PolicyAcceptance
from src.core.username_policy import Username
from src.core.name_policy import Name
from datetime import datetime
from uuid import UUID

from src.core.password_policy import NewPassword

from pydantic import BaseModel, EmailStr, Field, ConfigDict


class RegisterRequest(PolicyAcceptance):
    email: EmailStr
    username: Username
    first_name: Name
    last_name: Name
    password: NewPassword


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1, max_length=255)
    password: NewPassword


class MessageResponse(BaseModel):
    detail: str


class ForgotPasswordResponse(MessageResponse):
    resend_after: int


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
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
