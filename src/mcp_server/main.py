from fastmcp import FastMCP

from mcp_server.tools import github_tools, hubspot_tools, notion_tools, status

mcp = FastMCP(
    name="multi-source-mcp",
    instructions=(
        "MCP server that connects GitHub, Notion, and HubSpot. "
        "Prefer calling the 'status' tool first if you are unsure which sources are available. "
        "All write operations require an elevated scope."
    ),
)

github_tools.register(mcp)
notion_tools.register(mcp)
hubspot_tools.register(mcp)
status.register(mcp)

if __name__ == "__main__":
    mcp.run(transport="stdio")