from src.core.username_policy import Username
from pydantic import BaseModel, Field, EmailStr
from src.schemas.two_factor import Proof


class ProfileUpdateRequest(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=50)
    last_name: str | None = Field(default=None, min_length=1, max_length=50)
    bio: str | None = Field(default=None, max_length=2000)
    email: EmailStr | None = Field(default=None)
    password: str | None = Field(default=None, max_length=128)
    second_factor: Proof | None = None
    username: Username | None = None
