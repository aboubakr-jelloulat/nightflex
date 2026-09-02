import os
import httpx
from urllib.parse import quote
from typing import Optional
from dotenv import load_dotenv
from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.utils import normalize_info_hash

load_dotenv()

_SEARCH_URL = "https://apibay.org/q.php"
_NO_RESULTS_HASH = "0000000000000000000000000000000000000000"

_TRACKERS = [
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.tracker.cl:1337/announce"
]

_TMDB_FIND_URL = "https://api.themoviedb.org/3/find/{imdb_id}"
_TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"


class PirateBaySource:
    name = "The Pirate Bay"

    def __init__(self):
        self.access_token = os.getenv("TMDB_ACCESS_TOKEN")

        if not self.access_token:
            raise RuntimeError("TMDB_ACCESS_TOKEN is not configured")
    
    

    async def search(self, client: httpx.AsyncClient, title: str, year: str = None, tmdb_id: str = None) -> Optional[Torrent]:
        query = f"{title} {year}" if year else title

        try:
            response = await client.get(_SEARCH_URL, params={"q": query}, timeout=10.0)
            results = response.json()
        except (httpx.HTTPError, ValueError):
            return None

        best = self._pick_best(results, year)
        if not best:
            return None

        meta = await self._get_metadata_by_imdb(client, best.get("imdb"))

        return Torrent(
            title=best["name"],
            source=self.name,
            info_hash=normalize_info_hash(best.get("info_hash")),
            magnet=self._build_magnet(best["name"], best["info_hash"]),
            identifier=best.get("id"),
            size=self._format_size(best.get("size")),
            seeders=self._to_int(best.get("seeders")),
            leechers=self._to_int(best.get("leechers")),
            poster=meta["poster"],
            summary=meta["summary"],
            rating=meta["rating"],
            year=meta["year"] or year,
            tmdb_id=tmdb_id
        )

    async def _get_metadata_by_imdb(self, client: httpx.AsyncClient, imdb_id: Optional[str]) -> dict:
        default_meta = {"poster": None, "summary": None, "rating": None, "year": None}

        if not imdb_id or not self.access_token:
            return default_meta

        try:
            headers = {
                "Authorization": f"Bearer {self.access_token}",
                "Accept": "application/json"
            }
            
            response = await client.get(
                _TMDB_FIND_URL.format(imdb_id=imdb_id),
                params={"external_source": "imdb_id"}, headers=headers, timeout=5.0)
            
            if response.status_code != 200:
                return default_meta
                
            data = response.json()
        except (httpx.HTTPError, ValueError):
            return default_meta

        movie_results = data.get("movie_results") or []
        if not movie_results:
            return default_meta

        first_match = movie_results[0]
        poster_path = first_match.get("poster_path")
        release_date = first_match.get("release_date")

        return {
            "poster": f"{_TMDB_IMAGE_BASE}{poster_path}" if poster_path else None,
            "summary": first_match.get("overview"),
            "rating": first_match.get("vote_average"),
            "year": release_date.split("-")[0] if release_date else None
        }

    def _pick_best(self, results: list[dict], year: str = None) -> Optional[dict]:
        candidates = [r for r in results if r.get("info_hash") and r["info_hash"] != _NO_RESULTS_HASH
            and self._to_int(r.get("seeders")) > 0
        ]
        if not candidates:
            return None

        return max(candidates, key=lambda r: self._to_int(r.get("seeders", 0)) or 0)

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
        gb = total_bytes / (1024 ** 3) # 1 GB = 1024^3  1 MB = 1024^2 
        return f"{gb:.1f} GB" if gb >= 1 else f"{total_bytes / (1024 ** 2):.0f} MB"
