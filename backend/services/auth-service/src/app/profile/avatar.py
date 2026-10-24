from datetime import datetime, timezone
from io import BytesIO
from uuid import UUID

import asyncio
import warnings
import anyio
from PIL import Image, UnidentifiedImageError

from src.core.profile.avatar_signing import sign_avatar_url

AVATAR_TTL_SECONDS = 7 * 24 * 60 * 60


def avatar_url(user_id: UUID, has_avatar: bool) -> str | None:
    if not has_avatar:
        return None
    expires = int(datetime.now(timezone.utc).timestamp()) + AVATAR_TTL_SECONDS
    return sign_avatar_url(str(user_id), expires)


MAX_AVATAR_BYTES = 2 * 1024 * 1024
ALLOWED_AVATAR_TYPES = {"image/jpeg", "image/png", "image/webp"}


# Limit decoded memory as well as compressed bytes; shared with OAuth imports.
MAX_AVATAR_PIXELS = 16_000_000
MAX_AVATAR_DIMENSION = 8192
AVATAR_WORKERS = anyio.CapacityLimiter(2)
_avatar_jobs: set[asyncio.Task] = set()


async def process_avatar_async(data: bytes, content_type: str) -> bytes:
    # Native asyncio cancellation (including OAuth's timeout) must not release a
    # slot while its decoder thread still runs. The shielded job owns the slot.
    job = asyncio.create_task(anyio.to_thread.run_sync(process_avatar, data, content_type, limiter=AVATAR_WORKERS))
    _avatar_jobs.add(job)
    def finished(task):
        _avatar_jobs.discard(task)
        if not task.cancelled():
            task.exception()  # Retrieve failures even when the requester disconnected.
    job.add_done_callback(finished)
    return await asyncio.shield(job)


def process_avatar(data: bytes, content_type: str) -> bytes:
    if len(data) > MAX_AVATAR_BYTES:
        raise ValueError("avatar image must be 2MB or smaller")
    if content_type not in ALLOWED_AVATAR_TYPES:
        raise ValueError("avatar must be a JPEG, PNG, or WebP image")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with BytesIO(data) as source, Image.open(source) as original:
                if original.format not in {"JPEG", "PNG", "WEBP"}:
                    raise ValueError("avatar must be a JPEG, PNG, or WebP image")
                width, height = original.size
                if (min(width, height) < 1 or max(width, height) > MAX_AVATAR_DIMENSION
                        or width * height > MAX_AVATAR_PIXELS):
                    raise ValueError("avatar must be at most 16 megapixels and 8192 pixels per side")
                with original.convert("RGB") as rgb:
                    side = min(width, height)
                    left, top = (width - side) // 2, (height - side) // 2
                    with rgb.crop((left, top, left + side, top + side)) as cropped:
                        with cropped.resize((256, 256), Image.Resampling.LANCZOS) as resized, BytesIO() as out:
                            resized.save(out, format="WEBP", quality=85)
                            return out.getvalue()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValueError("invalid or oversized image data") from None
