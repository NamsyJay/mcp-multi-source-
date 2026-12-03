from fastmcp import FastMCP
from mcp_server.clients.github import GitHubClient
from mcp_server.clients.notion import NotionClient
from mcp_server.clients.hubspot import HubSpotClient

def register(mcp: FastMCP):
    @mcp.tool()
    async def status() -> dict:
        """Report reachability of each connected data source."""
        results = {}
        for name, client in [
            ("github", GitHubClient()),
            ("notion", NotionClient()),
            ("hubspot", HubSpotClient()),
        ]:
            try:
                await client.ping()
                results[name] = {"ok": True}
            except Exception as e:
                results[name] = {"ok": False, "error": str(e)}
        return {"ok": True, "sources": results}