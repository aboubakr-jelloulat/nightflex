from datetime import datetime, timezone
from io import BytesIO
from uuid import UUID

from PIL import Image

from src.core.security import sign_avatar_url

AVATAR_TTL_SECONDS = 7 * 24 * 60 * 60


def avatar_url(user_id: UUID, has_avatar: bool) -> str | None:
    if not has_avatar:
        return None
    expires = int(datetime.now(timezone.utc).timestamp()) + AVATAR_TTL_SECONDS
    return sign_avatar_url(str(user_id), expires)


MAX_AVATAR_BYTES = 2 * 1024 * 1024
ALLOWED_AVATAR_TYPES = {"image/jpeg", "image/png", "image/webp"}


def process_avatar(data: bytes, content_type: str) -> bytes:
    if len(data) > MAX_AVATAR_BYTES:
        raise ValueError("avatar image must be 2MB or smaller")
    if content_type not in ALLOWED_AVATAR_TYPES:
        raise ValueError("avatar must be a JPEG, PNG, or WebP image")

    try:
        img = Image.open(BytesIO(data))
        img = img.convert("RGB")
    except Exception:
        raise ValueError("invalid image data")

    width, height = img.size
    side = min(width, height)
    left = (width - side) // 2
    top = (height - side) // 2
    img = img.crop((left, top, left + side, top + side))
    img = img.resize((256, 256), Image.LANCZOS)

    out = BytesIO()
    img.save(out, format="WEBP", quality=85)
    return out.getvalue()
