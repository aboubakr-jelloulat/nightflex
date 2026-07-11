import os
from urllib.parse import quote

import httpx

from dotenv import load_dotenv

from src.core.entities.torrent import Torrent

load_dotenv()

# TPB itself runs on this JSON API (tpb.run and similar are just mirror
# domains fronting the same API) — no official API, but this is the one
# the real site uses, and what tools like qBittorrent's search plugins hit.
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
    """
    TPB only ever gives you an info_hash — there's no `.torrent` file URL,
    only a magnet link built from that hash. `torrent_url` is left unset
    on purpose; `Torrent` accepts magnet-only results.
    """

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

        poster = await self._get_poster_by_imdb(client, best.get("imdb"))

        return Torrent(
            title=best["name"],
            source=self.name,
            magnet=self._build_magnet(best["name"], best["info_hash"]),
            identifier=best.get("id"),
            size=self._format_size(best.get("size")),
            seeders=self._to_int(best.get("seeders")),
            leechers=self._to_int(best.get("leechers")),
            poster=poster,
        )

    @staticmethod
    async def _get_poster_by_imdb(client: httpx.AsyncClient, imdb_id: str | None) -> str | None:
        """
        apibay doesn't give a poster, but many entries carry an IMDb id.
        This is a precise id lookup via TMDB's /find endpoint NOT a
        fuzzy title search — it can't match the wrong movie the way
        searching TMDB by title/year could, so it doesn't bring back the
        mismatch problem this module otherwise avoids TMDB for.
        """
        if not imdb_id:
            return None

        api_key = os.getenv("TMDB_API_KEY")
        if not api_key:
            return None

        try:
            response = await client.get(
                _TMDB_FIND_URL.format(imdb_id=imdb_id), params={"api_key": api_key, "external_source": "imdb_id"},
            )
            data = response.json()
        except (httpx.HTTPError, ValueError):
            return None

        movie_results = data.get("movie_results") or []
        if not movie_results:
            return None

        poster_path = movie_results[0].get("poster_path")
        return f"{_TMDB_IMAGE_BASE}{poster_path}" if poster_path else None

    @staticmethod
    def _pick_best(results: list[dict], year: str = None) -> dict | None:
        candidates = [
            r for r in results
            if r.get("info_hash") and r["info_hash"] != _NO_RESULTS_HASH
        ]
        if not candidates:
            return None

        if year:
            # best-effort: apibay has no separate year field, so fall back
            # to matching it inside the release name if present
            year_matches = [r for r in candidates if year in r.get("name", "")]
            if year_matches:
                candidates = year_matches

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