"""
Helpers for deriving the info_hash used by infrastructure.db.models.DownloadedMovie.

info_hash is extracted from a magnet URI's xt=urn:btih:<hash> parameter, used to
dedupe the actual torrent/file (two different magnets can point to the same
torrent, but the same magnet should never be downloaded twice).

Movie identity itself is keyed by tmdb_id (the table's primary key) rather than
a derived hash, since TMDB ids are already a stable, unique identifier.
"""
import hashlib
from urllib.parse import parse_qs, urlparse


def extract_info_hash(magnet: str) -> str:
    """
    Extract the BTIH info-hash from a magnet URI's xt=urn:btih:<hash> parameter.
    Assumes the magnet has already been validated (e.g. via _validate_magnet)
    to actually contain a well-formed xt=urn:btih: value.

    Raises ValueError if the magnet doesn't contain a usable info-hash.
    """
    parsed = urlparse(magnet)
    query = parse_qs(parsed.query)
    xt_values = query.get("xt") or []
    for xt_value in xt_values:
        if xt_value.startswith("urn:btih:"):
            info_hash = xt_value.removeprefix("urn:btih:").strip()
            if info_hash:
                return info_hash.lower()
    raise ValueError("magnet does not contain a valid xt=urn:btih:<info-hash>")


def info_hash_from_torrent_url(torrent_url: str) -> str:
    """
    Fallback dedupe key for torrent_url sources (e.g. YTS download links) where
    there's no magnet to extract a real BTIH from. We hash the URL itself so it
    still satisfies the unique/not-null info_hash constraint predictably.

    NOTE: this is not a real BTIH — if you later fetch the .torrent file and
    parse it, prefer computing the real info-hash from the torrent's info
    dictionary instead and updating the row.
    """
    return hashlib.sha256(torrent_url.strip().encode("utf-8")).hexdigest()[:40]
