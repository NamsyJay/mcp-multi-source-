"""In-memory MCP security tests; no live HubSpot writes or reads."""

import unittest
from unittest.mock import AsyncMock, patch

from fastmcp import Client
from fastmcp.exceptions import ToolError

from mcp_server.main import mcp
from mcp_server.config import settings
from mcp_server.clients.hubspot_tools import HubSpotClient


class TestMCPSecurity(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # Fail safely if any HubSpot API request escapes the mocks.
        guard = patch.object(
            HubSpotClient,
            "_request",
            new_callable=AsyncMock,
            side_effect=AssertionError("Unexpected live HubSpot API request"),
        )
        self.api_request = guard.start()
        self.addCleanup(guard.stop)

    def tearDown(self):
        self.api_request.assert_not_called()

    async def test_mcp_read_allowed(self):
        tickets = [{"id": "test-001", "subject": "Synthetic ticket"}]

        with (
            patch.object(settings, "default_scope", "read"),
            patch.object(settings, "allowed_scopes", ["read"]),
            patch.object(
                HubSpotClient, "search_tickets",
                new_callable=AsyncMock, return_value=tickets,
            ) as mock_search,
        ):
            async with Client(mcp) as client:
                result = await client.call_tool(
                    "hubspot_search_tickets",
                    {"query": "CS-1042", "limit": 10},
                )

            self.assertEqual(result.structured_content, {
                "ok": True,
                "source": "hubspot",
                "data": tickets,
            })
            mock_search.assert_awaited_once()

    async def test_mcp_write_denied(self):
        with (
            patch.object(settings, "default_scope", "read"),
            patch.object(settings, "allowed_scopes", ["read"]),
            patch.object(
                HubSpotClient, "create_contact",
                new_callable=AsyncMock,
            ) as mock_create,
        ):
            async with Client(mcp) as client:
                with self.assertRaises(ToolError):
                    await client.call_tool(
                        "hubspot_create_contact",
                        {"email": "security-test@example.com"},
                    )

            mock_create.assert_not_called()

    async def test_mcp_privilege_escalation_denied(self):
        with (
            patch.object(settings, "default_scope", "read"),
            patch.object(settings, "allowed_scopes", ["read", "write", "admin"]),
            patch.object(
                HubSpotClient, "create_contact",
                new_callable=AsyncMock,
            ) as mock_create,
        ):
            async with Client(mcp) as client:
                with self.assertRaises(ToolError):
                    await client.call_tool(
                        "hubspot_create_contact",
                        {"email": "security-test@example.com", "scope": "admin"},
                    )

            mock_create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
