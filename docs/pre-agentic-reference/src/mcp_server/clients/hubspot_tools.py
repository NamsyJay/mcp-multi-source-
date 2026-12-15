from mcp_server.config import settings
from mcp_server.resilience import request_json


class HubSpotClient:
    def __init__(self):
        self.base = settings.hubspot_api_base.rstrip("/")
        self.headers = {
            "Authorization": f"Bearer {settings.hubspot_token}",
            "Content-Type": "application/json",
        }

    async def _request(self, method: str, path: str, **kwargs):
        read = method.upper() == "GET" or (
            method.upper() == "POST" and path in {
                "/crm/v3/objects/contacts/search",
                "/crm/v3/objects/tickets/search",
            }
        )
        return await request_json(
            "hubspot", settings.hubspot_token, method,
            f"{self.base}{path}", headers=self.headers, read=read, **kwargs,
        )

    async def ping(self) -> None:
        await self._request("GET", "/crm/v3/objects/contacts", params={"limit": 1})

    async def search_contacts(self, query: str, limit: int = 10) -> list[dict]:
        payload = {
            "query": query,
            "limit": min(limit, 20),
            "properties": ["email", "firstname", "lastname", "phone", "company"],
        }
        data = await self._request("POST", "/crm/v3/objects/contacts/search", json=payload)
        results = []
        for item in data.get("results", []):
            props = item.get("properties", {})
            results.append({
                "id": item["id"],
                "email": props.get("email"),
                "firstname": props.get("firstname"),
                "lastname": props.get("lastname"),
                "phone": props.get("phone"),
                "company": props.get("company"),
            })
        return results

    async def create_contact(self, email: str, firstname: str = "", lastname: str = "", phone: str = "") -> dict:
        properties = {"email": email}
        if firstname:
            properties["firstname"] = firstname
        if lastname:
            properties["lastname"] = lastname
        if phone:
            properties["phone"] = phone
        data = await self._request("POST", "/crm/v3/objects/contacts", json={"properties": properties})
        props = data.get("properties", {})
        return {
            "id": data["id"],
            "email": props.get("email"),
            "firstname": props.get("firstname"),
            "lastname": props.get("lastname"),
        }

    async def search_tickets(self, query: str, limit: int = 10) -> list[dict]:
        payload = {
            "query": query,
            "limit": max(1, min(limit, 20)),
            "properties": ["subject", "content", "hs_pipeline", "hs_pipeline_stage", "hs_ticket_priority", "createdate"],
        }
        data = await self._request("POST", "/crm/v3/objects/tickets/search", json=payload)
        return data.get("results", [])

    async def get_ticket(self, ticket_id: str) -> dict:
        return await self._request(
            "GET", f"/crm/v3/objects/tickets/{ticket_id}",
            params={"properties": "subject,content,hs_pipeline,hs_pipeline_stage,hs_ticket_priority,createdate"},
        )
