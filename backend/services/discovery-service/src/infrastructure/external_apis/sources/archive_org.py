import httpx

from src.core.entities.torrent import Torrent

_VIDEO_EXTENSIONS = (".mp4", ".mkv", ".avi", ".mov", ".webm")


class ArchiveOrgSource:
    """
    Archive.org has no seeders/leechers and no reliable poster/rating, so
    those are just left unset rather than guessed. Every item exposes a
    combined .torrent for all its files at a fixed URL, which is what we
    hand back.
    """

    name = "Archive.org"

    SEARCH_URL = "https://archive.org/advancedsearch.php"
    METADATA_URL = "https://archive.org/metadata/{identifier}"

    async def search(self, client: httpx.AsyncClient, title: str, year: str = None) -> Torrent | None:
        identifier = await self._find_identifier(client, title, year)
        if not identifier:
            return None
        return await self._build_torrent(client, identifier, title)

    async def _find_identifier(self, client: httpx.AsyncClient, title: str, year: str = None) -> str | None:
        query = f'title:("{title}") AND mediatype:(movies OR video)'
        if year:
            query += f" AND year:({year})"

        params = {"q": query, "fl[]": ["identifier", "title"], "rows": 1, "output": "json"}

        try:
            response = await client.get(self.SEARCH_URL, params=params)
            data = response.json()
        except (httpx.HTTPError, ValueError):
            return None

        docs = data.get("response", {}).get("docs") or []
        return docs[0].get("identifier") if docs else None

    async def _build_torrent(self, client: httpx.AsyncClient, identifier: str, title: str) -> Torrent | None:
        try:
            response = await client.get(self.METADATA_URL.format(identifier=identifier))
            metadata = response.json()
        except (httpx.HTTPError, ValueError):
            return None

        files = metadata.get("files") or []
        has_video = any(f.get("name", "").lower().endswith(_VIDEO_EXTENSIONS) for f in files)
        if not has_video:
            return None  # it's a text/review upload not an actual video  skip it

        return Torrent(
            title=metadata.get("metadata", {}).get("title", title),
            source=self.name,
            torrent_url=f"https://archive.org/download/{identifier}/{identifier}_archive.torrent",
            size=self._total_size(files),
        )

    @staticmethod
    def _total_size(files: list[dict]) -> str | None:
        total_bytes = sum(int(f["size"]) for f in files if str(f.get("size", "")).isdigit())
        if not total_bytes:
            return None
        gb = total_bytes / (1024 ** 3)
        return f"{gb:.1f} GB" if gb >= 1 else f"{total_bytes / (1024 ** 2):.0f} MB"