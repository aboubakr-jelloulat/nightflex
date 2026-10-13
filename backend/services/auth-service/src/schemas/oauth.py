from src.schemas.legal import PolicyAcceptance
from typing import Literal

from src.core.password_policy import MAX_PASSWORD_LENGTH
from pydantic import BaseModel, ConfigDict, Field


class OAuthEmailChallenge(BaseModel):
    mode: Literal["verify_email"] = "verify_email"
    csrf_token: str
    masked_email: str
    generation: int
    expires_in: int
    challenge_expires_in: int
    resend_after: int


class OAuthSession(BaseModel):
    csrf_token: str
    mode: Literal["sign_in", "register", "set_password", "link_account"]


class OAuthFinish(PolicyAcceptance):
    model_config = ConfigDict(extra="forbid")
    password: str | None = Field(default=None, max_length=MAX_PASSWORD_LENGTH)
    password_confirm: str | None = Field(default=None, max_length=MAX_PASSWORD_LENGTH)
