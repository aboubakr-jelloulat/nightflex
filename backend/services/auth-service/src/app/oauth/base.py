"""Small adapter contract; browser/account lifecycle belongs to the shared flow."""
from dataclasses import dataclass
from typing import TypedDict
from src.core.browser import browser_security as security
from src.core.config import settings


class Identity(TypedDict):
    subject: str
    email: str | None
    email_verified: bool
    username_seed: str | None
    first_name: str
    last_name: str
    picture_url: str | None


@dataclass
class Exchange:
    identity: Identity
    credential: str | None = None
    avatar_data: bytes | None = None


class Provider:
    key: str
    label: str
    setting_prefix: str
    oidc = False
    retains_credential = False

    @property
    def path(self):
        return f"/api/v1/auth/{self.key}"

    @property
    def cookie(self):
        return f"nightflex_{self.key}_flow"

    @property
    def error_key(self):
        return "intra42_error" if self.key == "42" else self.key + "_error"

    def setting(self, suffix):
        return getattr(settings, self.setting_prefix + "_" + suffix)

    def configured(self):
        try:
            return bool(self.setting("CLIENT_ID").strip() and self.setting("CLIENT_SECRET").strip()
                        and self.setting("REDIRECT_URI") == security.frontend_origin() + self.path + "/callback")
        except ValueError:
            return False

    def allowed_origin(self, origin):
        return security.allowed_request_origin(origin, self.setting("PROXY_ORIGIN"))

    def prepare(self):
        pass

    def stored_credential(self, link):
        return None

    def encrypt_credential(self, credential):
        return None

    def store_credential(self, link, credential):
        pass

    def authorization_url(self, state: str, nonce: str | None, verifier: str | None, *, consent=False) -> str:
        raise NotImplementedError

    def consent_retry_url(self, state, nonce, verifier, subject):
        return self.authorization_url(state, nonce, verifier, consent=True)

    async def exchange(self, code: str, attempt) -> Exchange:
        raise NotImplementedError

    def allowed_picture_url(self, value):
        raise NotImplementedError
