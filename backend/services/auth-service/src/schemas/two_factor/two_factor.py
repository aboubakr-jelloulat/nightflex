from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, EmailStr, field_validator


class Proof(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: Literal["totp", "email_code"]
    code: str = Field(pattern=r"^[0-9]{6}$")
    challenge_token: str | None = Field(default=None, min_length=32, max_length=128)

class PasswordConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=128)


class SensitiveRequest(PasswordConfirmation):
    second_factor: Proof | None = None


class VerifyRequest(Proof):
    challenge_token: str = Field(min_length=32, max_length=128)


class ChallengeResponse(BaseModel):
    status: Literal["two_factor_required"] = "two_factor_required"
    challenge_token: str
    expires_in: int
    methods: list[str] = ["totp"]
    csrf_token: str
    masked_email: str | None = None
    resend_after: int = 0
    generation: int = 0
    challenge_expires_in: int | None = None


class EmailChallengeResponse(BaseModel):
    challenge_token: str
    expires_in: int
    challenge_expires_in: int
    masked_email: str
    resend_after: int
    generation: int


class SecurityChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    purpose: Literal["deletion", "connection", "email_change"]
    target_email: EmailStr | None = None

    @field_validator("target_email")
    @classmethod
    def canonical_target(cls, value):
        return str(value).lower() if value is not None else None


class EmailChangeRequest(SensitiveRequest):
    email: EmailStr


class ChallengeTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    challenge_token: str = Field(min_length=32, max_length=128)


class EmailCodeConfirmation(ChallengeTokenRequest):
    code: str = Field(pattern=r"^[0-9]{6}$")


class StatusResponse(BaseModel):
    enabled: bool
    enabled_at: datetime | None
    method: Literal["email", "totp"] | None
    masked_email: str
    enrollment_available: bool
