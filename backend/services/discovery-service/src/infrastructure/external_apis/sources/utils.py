import re

_BTIH_RE = re.compile(r"xt=urn:btih:([a-zA-Z0-9]+)")
_URL_HASH_RE = re.compile(r"([A-F0-9]{40})", re.IGNORECASE)


def normalize_info_hash(raw: str | None) -> str | None:
    if not raw:
        return None
    return raw.strip().upper()


def extract_info_hash_from_magnet(magnet: str | None) -> str | None:
    if not magnet:
        return None
    match = _BTIH_RE.search(magnet)
    return normalize_info_hash(match.group(1)) if match else None


def extract_info_hash_from_url(url: str | None) -> str | None:
    if not url:
        return None
    match = _URL_HASH_RE.search(url)
    return normalize_info_hash(match.group(1)) if match else None
