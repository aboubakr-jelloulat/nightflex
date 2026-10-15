from src.schemas.legal import PolicyAcceptance
from typing import Literal

from src.core.password_policy import MAX_PASSWORD_LENGTH
from pydantic import BaseModel, ConfigDict, Field


class OAuthSession(BaseModel):
    csrf_token: str
    mode: Literal["sign_in", "register", "set_password", "link_account"]


class OAuthFinish(PolicyAcceptance):
    model_config = ConfigDict(extra="forbid")
    password: str | None = Field(default=None, max_length=MAX_PASSWORD_LENGTH)
    password_confirm: str | None = Field(default=None, max_length=MAX_PASSWORD_LENGTH)
