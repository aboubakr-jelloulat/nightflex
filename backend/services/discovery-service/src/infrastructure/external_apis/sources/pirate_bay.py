import os
import httpx
from urllib.parse import quote
from dotenv import load_dotenv
from src.core.entities.torrent import Torrent
from src.infrastructure.external_apis.sources.utils import normalize_info_hash

load_dotenv()

_SEARCH_URL = "https://apibay.org/q.php"


_NO_RESULTS_HASH = "0000000000000000000000000000000000000000"

_TRACKERS = [
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.tracker.cl:1337/announce",
    "udp://tracker.openbittorrent.com:6969/announce",
    "udp://exodus.desync.com:6969/announce",
]

_TMDB_FIND_URL = "https://api.themoviedb.org/3/find/{imdb_id}"
_TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"


class PirateBaySource:
    name = "The Pirate Bay"

    async def search(self, client: httpx.AsyncClient, title: str, year: str = None) -> Torrent | None:
        query = f"{title} {year}" if year else title

        try:
            response = await client.get(_SEARCH_URL, params={"q": query})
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
            year=meta["year"],
        )

    @staticmethod
    async def _get_metadata_by_imdb(client: httpx.AsyncClient, imdb_id: str | None) -> dict:
        default_meta = {"poster": None, "summary": None, "rating": None, "year": None}

        if not imdb_id:
            return default_meta

        api_key = os.getenv("TMDB_API_KEY")
        if not api_key:
            return default_meta

        try:
            response = await client.get(
                _TMDB_FIND_URL.format(imdb_id=imdb_id),
                params={"api_key": api_key, "external_source": "imdb_id"},
            )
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
            "year": release_date.split("-")[0] if release_date else None,
        }

    @staticmethod
    def _pick_best(results: list[dict], year: str = None) -> dict | None:
        candidates = [
            r for r in results
            if r.get("info_hash") and r["info_hash"] != _NO_RESULTS_HASH
            and (PirateBaySource._to_int(r.get("seeders")) or 0) > 0 # # Skip torrents with 0 seeders 
        ]
        if not candidates:
            return None

        # if year:
        #     year_matches = [r for r in candidates if year in r.get("name", "")]
        #     if year_matches:
        #         candidates = year_matches

        return max(candidates, key=lambda r: PirateBaySource._to_int(r.get("seeders")) or 0)

    @staticmethod
    def _build_magnet(name: str, info_hash: str) -> str:
        trackers = "&".join(f"tr={quote(t)}" for t in _TRACKERS)
        return f"magnet:?xt=urn:btih:{info_hash}&dn={quote(name)}&{trackers}"

    @staticmethod
    def _to_int(value) -> int | None:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _format_size(value) -> str | None:
        total_bytes = PirateBaySource._to_int(value)
        if not total_bytes:
            return None
        gb = total_bytes / (1024 ** 3)
        return f"{gb:.1f} GB" if gb >= 1 else f"{total_bytes / (1024 ** 2):.0f} MB"
