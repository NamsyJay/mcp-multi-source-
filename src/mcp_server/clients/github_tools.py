from typing import Any

import httpx

from mcp_server.config import settings
from mcp_server.errors import SourceError, SourceErrorCode

class GitHubClient:
    def __init__(self):
        self.base = settings.github_api_base.rstrip("/")
        self.headers = {
            "Authorization": f"Bearer {settings.github_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    async def _request(self, method: str, path: str, **kwargs) -> Any:
        url = f"{self.base}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.request(method, url, headers=self.headers, **kwargs)
            except httpx.RequestError as e:
                raise SourceError(
                    "github",
                    SourceErrorCode.UPSTREAM_DOWN,
                    f"Network error talking to GitHub: {e}",
                ) from e

        if resp.status_code == 401:
            raise SourceError("github", SourceErrorCode.AUTH_EXPIRED, "GitHub token is invalid or expired")
        if resp.status_code == 403 and "rate limit" in resp.text.lower():
            raise SourceError(
                "github",
                SourceErrorCode.RATE_LIMITED,
                "GitHub API rate limit exceeded",
                details={"retry_after": resp.headers.get("Retry-After")},
            )
        if resp.status_code == 404:
            raise SourceError("github", SourceErrorCode.NOT_FOUND, f"Resource not found: {path}")
        if resp.status_code >= 400:
            raise SourceError(
                "github",
                SourceErrorCode.UNKNOWN,
                f"GitHub API error {resp.status_code}: {resp.text[:300]}",
            )
        return resp.json() if resp.content else {}

    async def ping(self) -> None:
        await self._request("GET", "/user")

    async def list_issues(self, repo: str, state: str = "open", limit: int = 10) -> list[dict]:
        data = await self._request(
            "GET",
            f"/repos/{repo}/issues",
            params={"state": state, "per_page": min(limit, 50)},
        )
        # Filter out pull requests (GitHub returns them in the issues endpoint)
        return [
            {
                "number": i["number"],
                "title": i["title"],
                "state": i["state"],
                "html_url": i["html_url"],
                "user": i["user"]["login"],
                "created_at": i["created_at"],
            }
            for i in data
            if "pull_request" not in i
        ][:limit]

    async def create_issue(self, repo: str, title: str, body: str = "") -> dict:
        data = await self._request(
            "POST",
            f"/repos/{repo}/issues",
            json={"title": title, "body": body},
        )
        return {
            "number": data["number"],
            "title": data["title"],
            "html_url": data["html_url"],
            "state": data["state"],
        }