from typing import Optional
from urllib.parse import quote

from dotenv import load_dotenv

from src.core.secrets import get_secret
from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.http_client import get_json

load_dotenv()

_SEARCH_URL = "https://apibay.org/q.php"
_NO_RESULTS_HASH = "0000000000000000000000000000000000000000"

_TRACKERS = [
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.tracker.cl:1337/announce",
    "udp://tracker.torrent.eu.org:451/announce"
]

_TMDB_FIND_URL = "https://api.themoviedb.org/3/find/{imdb_id}"
_TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"


class PirateBaySource:
    name = "The Pirate Bay"
    MIN_SEEDS = 10

    def __init__(self):
        self.access_token = get_secret("TMDB_ACCESS_TOKEN")
        if not self.access_token:
            raise RuntimeError("TMDB_ACCESS_TOKEN is not configured")

        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json",
        }

    async def search(self, title: str, year: Optional[str] = None, tmdb_id: Optional[str] = None,
        imdb_id: Optional[str] = None) -> Optional[Torrent]:
        if not isinstance(imdb_id, str) or not imdb_id.startswith("tt") or not imdb_id[2:].isdigit():
            return None
        query = f"{title} {year}" if year else title

        try:
            results = await get_json(_SEARCH_URL, params={"q": query})
        except Exception:
            return None

        if not isinstance(results, list):
            return None

        best = self._pick_best(results, imdb_id)
        if not best:
            return None
        if not isinstance(best.get("name"), str):
            return None

        meta = await self._get_metadata_by_imdb(best.get("imdb"))

        return Torrent(
            title=best["name"],
            source=self.name,
            info_hash=best["info_hash"],
            magnet=self._build_magnet(best["name"], best["info_hash"]),
            identifier=best.get("id"),
            size=self._format_size(best.get("size")),
            seeders=self._to_int(best.get("seeders")),
            leechers=self._to_int(best.get("leechers")),
            poster=meta["poster"],
            summary=meta["summary"],
            rating=meta["rating"],
            year=meta["year"] or year,
            tmdb_id=tmdb_id,
        )

    async def _get_metadata_by_imdb(self, imdb_id: Optional[str]) -> dict:
        default_meta = {"poster": None, "summary": None, "rating": None, "year": None}
        if not isinstance(imdb_id, str) or not imdb_id.startswith("tt") or not imdb_id[2:].isdigit() or not self.access_token:
            return default_meta

        try:
            data = await get_json(
                _TMDB_FIND_URL.format(imdb_id=imdb_id),
                params={"external_source": "imdb_id"},
                headers=self.headers,
            )
        except Exception:
            return default_meta

        if not isinstance(data, dict):
            return default_meta

        movie_results = data.get("movie_results") or []
        if not movie_results:
            return default_meta

        first_match = movie_results[0]
        if not isinstance(first_match, dict):
            return default_meta
        poster_path = first_match.get("poster_path")
        release_date = first_match.get("release_date")

        return {
            "poster": f"{_TMDB_IMAGE_BASE}{poster_path}" if poster_path else None,
            "summary": first_match.get("overview"),
            "rating": first_match.get("vote_average"),
            "year": release_date.split("-")[0] if release_date else None,
        }

    def _pick_best(self, results: list[dict], imdb_id: str) -> Optional[dict]:
        for r in results:
            if not isinstance(r, dict):
                continue
            info_hash = r.get("info_hash")
            seeders = self._to_int(r.get("seeders"))
            leechers = self._to_int(r.get("leechers"))
            if (
                isinstance(info_hash, str)
                and len(info_hash) == 40
                and info_hash != _NO_RESULTS_HASH
                and r.get("imdb") == imdb_id
                and seeders is not None and seeders > self.MIN_SEEDS
                and leechers is not None and leechers > self.MIN_SEEDS
            ):
                return r
        return None

    def _build_magnet(self, name: str, info_hash: str) -> str:
        trackers = "&".join(f"tr={quote(t)}" for t in _TRACKERS)
        return f"magnet:?xt=urn:btih:{info_hash}&dn={quote(name)}&{trackers}"

    @staticmethod
    def _to_int(value) -> Optional[int]:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _format_size(value) -> Optional[str]:
        total_bytes = PirateBaySource._to_int(value)
        if not total_bytes:
            return None
        gb = total_bytes / (1024 ** 3) # Convert bytes to GB
        return f"{gb:.1f} GB" if gb >= 1 else f"{total_bytes / (1024 ** 2):.0f} MB"
