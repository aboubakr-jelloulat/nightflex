import hashlib
import hmac
import re
import time
from urllib.parse import urlencode
import httpx
from src.app.oauth import profile
from src.app.oauth.base import Provider, Exchange
from src.core.config import settings


class Facebook(Provider):
    key = "facebook"
    label = "Facebook"
    setting_prefix = "FACEBOOK"

    def configured(self):
        return bool(super().configured() and re.fullmatch(r"v[1-9][0-9]*\.0", settings.FACEBOOK_GRAPH_API_VERSION))

    @property
    def graph_url(self):
        return "https://graph.facebook.com/" + settings.FACEBOOK_GRAPH_API_VERSION

    def authorization_url(self, state, nonce=None, verifier=None, *, consent=False):
        return (
            "https://www.facebook.com/"
            + settings.FACEBOOK_GRAPH_API_VERSION
            + "/dialog/oauth?"
            + urlencode(
                {
                    "client_id": self.setting("CLIENT_ID"),
                    "redirect_uri": self.setting("REDIRECT_URI"),
                    "response_type": "code",
                    "scope": "public_profile,email",
                    "state": state,
                }
            )
        )

    def allowed_picture_url(self, value):
        return profile.picture_url(value, hosts=("fbcdn.net", "fbsbx.com"), suffixes=(".fbcdn.net", ".fbsbx.com"))

    def validate_token(self, data):
        if not isinstance(data, dict) or data.get("is_valid") is not True:
            raise ValueError("Invalid Facebook token")
        subject = data.get("user_id")
        if data.get("app_id") != self.setting("CLIENT_ID") or data.get("type") != "USER":
            raise ValueError("Wrong Facebook application or token type")
        if not isinstance(subject, str) or not subject.isascii() or not subject.isdigit() or len(subject) > 255:
            raise ValueError("Missing Facebook subject")
        expiry = data.get("expires_at")
        if type(expiry) is not int or expiry <= time.time():
            raise ValueError("Expired Facebook token")
        data_expiry = data.get("data_access_expires_at")
        if data_expiry is not None and (
            type(data_expiry) is not int or (data_expiry != 0 and data_expiry <= time.time())
        ):
            raise ValueError("Expired Facebook data access")
        return subject

    def normalize_identity(self, data, subject):
        if not isinstance(data, dict) or data.get("id") != subject:
            raise ValueError("Facebook profile does not match token")
        email = profile.email(data.get("email"), optional=True)
        picture = data.get("picture")
        picture = picture.get("data") if isinstance(picture, dict) else None
        return {
            "subject": subject,
            "email": email,
            "email_verified": False,
            "username_seed": email,
            "first_name": profile.name(data.get("first_name")),
            "last_name": profile.name(data.get("last_name")),
            "picture_url": (self.allowed_picture_url(picture.get("url")) if isinstance(picture, dict) else None),
        }

    async def exchange(self, code, attempt):
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
            response = await client.get(
                self.graph_url + "/oauth/access_token",
                params={
                    "client_id": self.setting("CLIENT_ID"),
                    "client_secret": self.setting("CLIENT_SECRET"),
                    "redirect_uri": self.setting("REDIRECT_URI"),
                    "code": code,
                },
            )
            response.raise_for_status()
            token = profile.access_token(response.json().get("access_token"))
            response = await client.get(
                self.graph_url + "/debug_token",
                params={"input_token": token},
                headers={"Authorization": "Bearer " + self.setting("CLIENT_ID") + "|" + self.setting("CLIENT_SECRET")},
            )
            response.raise_for_status()
            subject = self.validate_token(response.json().get("data"))
            proof = hmac.new(self.setting("CLIENT_SECRET").encode(), token.encode(), hashlib.sha256).hexdigest()
            response = await client.get(
                self.graph_url + "/me",
                headers={"Authorization": "Bearer " + token},
                params={"fields": "id,email,first_name,last_name,picture.type(large)", "appsecret_proof": proof},
            )
            response.raise_for_status()
            return Exchange(self.normalize_identity(response.json(), subject))
