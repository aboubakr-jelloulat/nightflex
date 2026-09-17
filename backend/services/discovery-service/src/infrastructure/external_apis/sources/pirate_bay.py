import httpx
import re
from urllib.parse import quote
from typing import Optional
from src.core.entities.torrent import Torrent

_SEARCH_URL = "https://apibay.org/q.php"
_NO_RESULTS_HASH = "0000000000000000000000000000000000000000"

_TRACKERS = [
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.tracker.cl:1337/announce"
]

class PirateBaySource:
    name = "The Pirate Bay"

    async def search(self, client: httpx.AsyncClient, title: str, year: str = None, tmdb_id: str = None) -> Optional[Torrent]:
        query = f"{title} {year}" if year else title

        try:
            response = await client.get(_SEARCH_URL, params={"q": query})
            results = response.json()
        except (httpx.HTTPError, ValueError):
            return None

        if not isinstance(results, list):
            return None

        best = self._pick_best(results, title, year)
        if not best:
            return None

        return Torrent(
            title=best["name"],
            source=self.name,
            magnet=self._build_magnet(best["name"], best["info_hash"]),
            identifier=best.get("id"),
            size=self._format_size(best.get("size")),
            seeders=self._to_int(best.get("seeders")),
            leechers=self._to_int(best.get("leechers")),
            year=year,
            tmdb_id=tmdb_id
        )

    def _pick_best(self, results: list[dict], title: str, year: str = None) -> Optional[dict]:
        normalized_title = self._normalize_title(title)
        title_tokens = normalized_title.split()
        candidates = []
        for result in results:
            name = result.get("name")
            if not name or not result.get("info_hash") or result["info_hash"] == _NO_RESULTS_HASH:
                continue
            if self._to_int(result.get("seeders")) <= 0:
                continue

            normalized_name = self._normalize_title(name)
            # One-word searches are especially vulnerable to unrelated titles
            # which merely contain that word (for example, a sequel or parody).
            # Require the requested title to be at the beginning in that case.
            if len(title_tokens) == 1 and not normalized_name.startswith(normalized_title):
                continue
            if len(title_tokens) > 1 and not all(token in normalized_name for token in title_tokens):
                continue
            candidates.append(result)
        if not candidates:
            return None

        return max(
            candidates,
            key=lambda result: (
                self._normalize_title(result["name"]).startswith(normalized_title),
                bool(year and year in result["name"]),
                self._to_int(result.get("seeders", 0)) or 0,
            ),
        )

    @staticmethod
    def _normalize_title(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()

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
