from pydantic import BaseModel, ConfigDict, Field


class RegistrationDetails(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    email: str
    username: str
    first_name: str
    last_name: str


class RegistrationSession(BaseModel):
    csrf_token: str
    masked_email: str
    expires_in: int
    challenge_expires_in: int
    resend_after: int
    generation: int
    registration: RegistrationDetails


class RegistrationCode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern=r"^[0-9]{6}$")
