from fastmcp import FastMCP
from mcp_server.clients.github import GitHubClient
from mcp_server.access_control import require_scope
from mcp_server.errors import SourceError

def register(mcp: FastMCP):
    client = GitHubClient()

    @mcp.tool()
    @require_scope("read")
    async def github_list_issues(repo: str, state: str = "open", limit: int = 10) -> dict:
        """List issues for a GitHub repository. repo format: owner/name"""
        try:
            issues = await client.list_issues(repo, state=state, limit=limit)
            return {"ok": True, "source": "github", "data": issues}
        except SourceError as e:
            return e.to_tool_result()

    @mcp.tool()
    @require_scope("write")
    async def github_create_issue(repo: str, title: str, body: str = "") -> dict:
        """Create a new issue in a GitHub repository."""
        try:
            issue = await client.create_issue(repo, title=title, body=body)
            return {"ok": True, "source": "github", "data": issue}
        except SourceError as e:
            return e.to_tool_result()