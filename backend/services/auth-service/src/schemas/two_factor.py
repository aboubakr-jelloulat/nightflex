from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, EmailStr

from src.schemas.auth import TokenResponse


class Proof(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: Literal["totp", "email_code"]
    code: str = Field(pattern=r"^[0-9]{6}$")
    challenge_token: str | None = Field(default=None, min_length=32, max_length=128)

class SensitiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=128)
    second_factor: Proof | None = None


class DisableRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OperationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_token: str = Field(min_length=32, max_length=128)


class ConfirmRequest(OperationRequest):
    code: str = Field(pattern=r"^[0-9]{6}$")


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


class EmailChangeRequest(SensitiveRequest):
    email: EmailStr


class ChallengeTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    challenge_token: str = Field(min_length=32, max_length=128)


class EmailChangeConfirm(ChallengeTokenRequest):
    code: str = Field(pattern=r"^[0-9]{6}$")


class SetupResponse(BaseModel):
    operation_token: str
    secret: str
    provisioning_uri: str
    expires_in: int


class ManagementResponse(TokenResponse):
    pass


class StatusResponse(BaseModel):
    enabled: bool
    enabled_at: datetime | None
    method: Literal["email", "totp"] | None
    masked_email: str
    enrollment_available: bool
