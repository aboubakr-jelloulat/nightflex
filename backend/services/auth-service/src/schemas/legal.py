"""Explicit, versioned acceptance for new accounts only."""
from pydantic import BaseModel, StrictBool, Field
from fastapi import HTTPException

TERMS_VERSION = "2026-10-10"
PRIVACY_VERSION = "2026-10-10"


class PolicyAcceptance(BaseModel):
    policies_accepted: StrictBool = False
    terms_version: str | None = Field(default=None, max_length=32)
    privacy_version: str | None = Field(default=None, max_length=32)


def require_policy_acceptance(payload):
    if payload is None or payload.policies_accepted is not True:
        raise HTTPException(400, "Agree to the Terms of Service and acknowledge the Privacy Policy to create an account.")
    if payload.terms_version != TERMS_VERSION or payload.privacy_version != PRIVACY_VERSION:
        raise HTTPException(400, "The policies have changed. Reload the registration page and review them before continuing.")
