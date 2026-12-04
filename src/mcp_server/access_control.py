from typing import Callable
from functools import wraps
from mcp_server.config import settings
from mcp_server.errors import SourceError, SourceErrorCode

# Simple static policy
TOOL_SCOPES = {
    # GitHub
    "github_list_issues": {"read", "write", "admin"},
    "github_create_issue": {"write", "admin"},
    # Notion
    "notion_search": {"read", "write", "admin"},
    "notion_create_page": {"write", "admin"},
    # HubSpot
    "hubspot_search_contacts": {"read", "write", "admin"},
    "hubspot_create_contact": {"write", "admin"},
    # Meta
    "status": {"read", "write", "admin"},
}

def require_scope(min_scope: str = "read"):
    """Decorator that enforces a minimum scope for a tool."""
    order = {"read": 0, "write": 1, "admin": 2}

    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, scope: str | None = None, **kwargs):
            effective = scope or settings.default_scope
            if effective not in settings.allowed_scopes:
                raise SourceError(
                    "access_control",
                    SourceErrorCode.PERMISSION_DENIED,
                    f"Unknown scope: {effective}",
                )
            if order[effective] < order[min_scope]:
                raise SourceError(
                    "access_control",
                    SourceErrorCode.PERMISSION_DENIED,
                    f"Tool requires scope '{min_scope}', got '{effective}'",
                )
            return await func(*args, **kwargs)
        return wrapper
    return decorator