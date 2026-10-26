from urllib.parse import urlencode
import httpx
from src.app.oauth import profile
from src.app.oauth.base import Provider, Exchange


class FortyTwo(Provider):
    key = "42"
    label = "42 Intra"
    setting_prefix = "INTRA42"

    def authorization_url(self, state, nonce=None, verifier=None, *, consent=False):
        return "https://api.intra.42.fr/oauth/authorize?" + urlencode(
            {
                "client_id": self.setting("CLIENT_ID"),
                "redirect_uri": self.setting("REDIRECT_URI"),
                "response_type": "code",
                "scope": "public",
                "state": state,
            }
        )

    def allowed_picture_url(self, value):
        return profile.picture_url(value, hosts=("cdn.intra.42.fr",))

    def normalize_identity(self, data):
        if not isinstance(data, dict) or type(data.get("id")) is not int or data["id"] <= 0:
            raise ValueError("Missing 42 identity")
        subject, login = str(data["id"]), data.get("login")
        if len(subject) > 255 or not isinstance(login, str) or not 1 <= len(login.strip()) <= 255:
            raise ValueError("Invalid 42 identity")
        raw_image = data.get("image")
        image = raw_image if isinstance(raw_image, dict) else {}
        versions = image.get("versions")
        versions = versions if isinstance(versions, dict) else {}
        return {
            "subject": subject,
            "username_seed": login.strip(),
            "email": profile.email(data.get("email")),
            "email_verified": False,
            "first_name": profile.name(data.get("first_name")),
            "last_name": profile.name(data.get("last_name")),
            "picture_url": next(
                (
                    url
                    for value in (
                        versions.get("medium"),
                        image.get("link"),
                        raw_image,
                        data.get("image_url"),
                        versions.get("small"),
                        versions.get("large"),
                    )
                    if (url := self.allowed_picture_url(value)) is not None
                ),
                None,
            ),
        }

    async def exchange(self, code, attempt):
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
            response = await client.post(
                "https://api.intra.42.fr/oauth/token",
                data={
                    "code": code,
                    "client_id": self.setting("CLIENT_ID"),
                    "client_secret": self.setting("CLIENT_SECRET"),
                    "redirect_uri": self.setting("REDIRECT_URI"),
                    "grant_type": "authorization_code",
                },
            )
            response.raise_for_status()
            token = profile.access_token(response.json().get("access_token"))
            response = await client.get("https://api.intra.42.fr/v2/me", headers={"Authorization": "Bearer " + token})
            response.raise_for_status()
            identity = self.normalize_identity(response.json())
        avatar = await profile.import_avatar(
            identity["picture_url"], validate_url=self.allowed_picture_url, access_token=token
        )
        return Exchange(identity, avatar_data=avatar)
