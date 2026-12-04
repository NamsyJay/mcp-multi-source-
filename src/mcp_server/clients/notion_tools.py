from typing import Any

import httpx

from mcp_server.config import settings
from mcp_server.errors import SourceError, SourceErrorCode

class NotionClient:
    def __init__(self):
        self.base = "https://api.notion.com/v1"
        self.headers = {
            "Authorization": f"Bearer {settings.notion_token}",
            "Notion-Version": settings.notion_version,
            "Content-Type": "application/json",
        }

    async def _request(self, method: str, path: str, **kwargs) -> Any:
        url = f"{self.base}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.request(method, url, headers=self.headers, **kwargs)
            except httpx.RequestError as e:
                raise SourceError(
                    "notion",
                    SourceErrorCode.UPSTREAM_DOWN,
                    f"Network error talking to Notion: {e}",
                ) from e

        if resp.status_code == 401:
            raise SourceError("notion", SourceErrorCode.AUTH_EXPIRED, "Notion token is invalid or expired")
        if resp.status_code == 404:
            raise SourceError("notion", SourceErrorCode.NOT_FOUND, f"Resource not found: {path}")
        if resp.status_code == 429:
            raise SourceError(
                "notion",
                SourceErrorCode.RATE_LIMITED,
                "Notion rate limit exceeded",
                details={"retry_after": resp.headers.get("Retry-After")},
            )
        if resp.status_code >= 400:
            raise SourceError(
                "notion",
                SourceErrorCode.UNKNOWN,
                f"Notion API error {resp.status_code}: {resp.text[:300]}",
            )
        return resp.json() if resp.content else {}

    async def ping(self) -> None:
        # Lightweight call that requires a valid token
        await self._request("GET", "/users/me")

    async def search(self, query: str, page_size: int = 10) -> list[dict]:
        data = await self._request(
            "POST",
            "/search",
            json={"query": query, "page_size": min(page_size, 20)},
        )
        results = []
        for item in data.get("results", []):
            title = "Untitled"
            if item.get("object") == "page":
                props = item.get("properties", {})
                for prop in props.values():
                    if prop.get("type") == "title" and prop.get("title"):
                        title = "".join(t.get("plain_text", "") for t in prop["title"])
                        break
            results.append(
                {
                    "id": item["id"],
                    "object": item["object"],
                    "title": title,
                    "url": item.get("url"),
                    "last_edited_time": item.get("last_edited_time"),
                }
            )
        return results

    async def create_page(self, parent_page_id: str, title: str, content: str = "") -> dict:
        children = []
        if content:
            children.append(
                {
                    "object": "block",
                    "type": "paragraph",
                    "paragraph": {
                        "rich_text": [{"type": "text", "text": {"content": content[:2000]}}]
                    },
                }
            )

        data = await self._request(
            "POST",
            "/pages",
            json={
                "parent": {"page_id": parent_page_id},
                "properties": {
                    "title": {
                        "title": [{"type": "text", "text": {"content": title}}]
                    }
                },
                "children": children,
            },
        )
        return {
            "id": data["id"],
            "url": data.get("url"),
            "created_time": data.get("created_time"),
        }