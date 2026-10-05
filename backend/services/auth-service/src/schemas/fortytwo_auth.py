from src.core.password_policy import MAX_PASSWORD_LENGTH
from pydantic import BaseModel, ConfigDict, Field


class FortyTwoSession(BaseModel):
    csrf_token: str
    requires_password: bool
    is_new_user: bool


class FortyTwoFinish(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str | None = Field(default=None, max_length=MAX_PASSWORD_LENGTH)
    password_confirm: str | None = Field(default=None, max_length=MAX_PASSWORD_LENGTH)
