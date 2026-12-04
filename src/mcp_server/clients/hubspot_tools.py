from typing import Any

import httpx

from mcp_server.config import settings
from mcp_server.errors import SourceError, SourceErrorCode

class HubSpotClient:
    def __init__(self):
        self.base = settings.hubspot_api_base.rstrip("/")
        self.headers = {
            "Authorization": f"Bearer {settings.hubspot_token}",
            "Content-Type": "application/json",
        }

    async def _request(self, method: str, path: str, **kwargs) -> Any:
        url = f"{self.base}{path}"
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.request(method, url, headers=self.headers, **kwargs)
            except httpx.RequestError as e:
                raise SourceError(
                    "hubspot",
                    SourceErrorCode.UPSTREAM_DOWN,
                    f"Network error talking to HubSpot: {e}",
                ) from e

        if resp.status_code == 401:
            raise SourceError("hubspot", SourceErrorCode.AUTH_EXPIRED, "HubSpot token is invalid or expired")
        if resp.status_code == 404:
            raise SourceError("hubspot", SourceErrorCode.NOT_FOUND, f"Resource not found: {path}")
        if resp.status_code == 429:
            raise SourceError(
                "hubspot",
                SourceErrorCode.RATE_LIMITED,
                "HubSpot rate limit exceeded",
                details={"retry_after": resp.headers.get("Retry-After")},
            )
        if resp.status_code >= 400:
            raise SourceError(
                "hubspot",
                SourceErrorCode.UNKNOWN,
                f"HubSpot API error {resp.status_code}: {resp.text[:300]}",
            )
        return resp.json() if resp.content else {}

    async def ping(self) -> None:
        # Simple authenticated call
        await self._request("GET", "/crm/v3/objects/contacts", params={"limit": 1})

    async def search_contacts(self, query: str, limit: int = 10) -> list[dict]:
        """Search contacts by email, name, or other properties."""
        payload = {
            "query": query,
            "limit": min(limit, 20),
            "properties": ["email", "firstname", "lastname", "phone", "company"],
        }
        data = await self._request("POST", "/crm/v3/objects/contacts/search", json=payload)
        results = []
        for item in data.get("results", []):
            props = item.get("properties", {})
            results.append(
                {
                    "id": item["id"],
                    "email": props.get("email"),
                    "firstname": props.get("firstname"),
                    "lastname": props.get("lastname"),
                    "phone": props.get("phone"),
                    "company": props.get("company"),
                }
            )
        return results

    async def create_contact(
        self,
        email: str,
        firstname: str = "",
        lastname: str = "",
        phone: str = "",
    ) -> dict:
        properties = {"email": email}
        if firstname:
            properties["firstname"] = firstname
        if lastname:
            properties["lastname"] = lastname
        if phone:
            properties["phone"] = phone

        data = await self._request(
            "POST",
            "/crm/v3/objects/contacts",
            json={"properties": properties},
        )
        props = data.get("properties", {})
        return {
            "id": data["id"],
            "email": props.get("email"),
            "firstname": props.get("firstname"),
            "lastname": props.get("lastname"),
        }