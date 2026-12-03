from fastmcp import FastMCP
from mcp_server.config import settings
from mcp_server.access_control import filter_tools_for_scope
from mcp_server.tools import github_tools, notion_tools, hubspot_tools, status

mcp = FastMCP(
    name="Multi-source-mcp",
    instructions=(
        "MCP server that connects Github, Notion, HubSpot."
        "Use the status tool first if you are unsure which sources are available."
    ),
)

# Register Tools
github_tools.register(mcp)
notion_tools.register(mcp)
hubspot_tools.register(mcp)
status.tools.register(mcp)

if __name__ == "__main__":
    mcp.run(transport="stdio")
    