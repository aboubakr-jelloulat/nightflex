import httpx
from .base import TorrentSource


class ArchiveOrgSource(TorrentSource):

    @property
    def name(self) -> str:
        return "Archive.org"

    async def search(self, title: str, year: str = None) -> str:
        try:
            # Search only movies and videos
            query = f'title:("{title}") AND mediatype:(movies OR video)'

            if year:
                query += f" AND year:{year}"

            url = "https://archive.org/advancedsearch.php"

            params = {
                "q": query,
                "fl[]": [
                    "title",
                    "identifier",
                    "downloads",
                    "year",
                    "mediatype",
                ],
                "rows": 3,
                "page": 1,
                "output": "json",
            }

            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(url, params=params)

                if response.status_code != 200:
                    return None

                data = response.json()
                docs = data.get("response", {}).get("docs", [])

                for doc in docs:
                    identifier = doc.get("identifier")

                    if identifier:
                        details_page = f"https://archive.org/details/{identifier}"
                        # print(f"[Archive.org] Preview: {details_page}")

                        return f"https://archive.org/download/{identifier}/{identifier}_archive.torrent"

                return None

        except Exception as e:
            print(f"Archive.org error: {e}")
            return None