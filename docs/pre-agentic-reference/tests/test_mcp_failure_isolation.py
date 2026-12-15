"""MCP acceptance tests. Requires integration of resilience.py and status.py.

All outbound HTTPX calls use MockTransport, never real SaaS endpoints.
"""
import asyncio
from collections import Counter
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx
from fastmcp import Client
from mcp_server.main import mcp
from mcp_server.config import settings
from mcp_server import resilience as r

SOURCES = ("github", "notion", "hubspot")
TOOLS = {
    "github": ("github_list_issues", {"repo": "Jayfav/payment-api", "state": "open", "limit": 10}),
    "notion": ("notion_list_child_pages", {"page_id": "432aefa1-7638-8028-9867-e9aa02e6b7bd"}),
    "hubspot": ("hubspot_search_tickets", {"query": "CS-1042", "limit": 10}),
}


class TestMCPFailureIsolation(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        r._rate_until.clear()
        self.addCleanup(r._rate_until.clear)

    async def scenario(self, failed, failure, expected):
        calls = Counter()

        async def handler(request):
            host = request.url.host
            source = {"api.github.com": "github", "api.notion.com": "notion",
                      "api.hubapi.com": "hubspot"}.get(host)
            if not source:
                raise AssertionError("Unexpected HTTP host")
            calls[source] += 1
            if source == failed:
                if failure == "timeout":
                    await asyncio.sleep(1)
                    return httpx.Response(200, json={})
                return httpx.Response(failure, headers={"Retry-After": "90"} if failure == 429 else {},
                                      json={"message": "DO_NOT_EXPOSE"})
            if source == "github":
                if request.url.path.endswith("/issues"):
                    return httpx.Response(200, json=[{"id": 1, "number": 47,
                        "title": "PAY-047", "body": "fixture", "state": "open",
                        "html_url": "https://github.com/example/example/issues/47",
                        "labels": [], "user": {"login": "fixture"}, "created_at": "2026-12-10T00:00:00Z", "updated_at": "2026-12-10T00:00:00Z"}])
                return httpx.Response(200, json={"id": 1, "login": "fixture"})
            if source == "notion" and request.url.path.endswith("/children"):
                return httpx.Response(200, json={"results": [{"id": "fixture-page",
                    "type": "child_page", "child_page": {"title": "RB-003"}}], "has_more": False})
            if source == "hubspot":
                return httpx.Response(200, json={"results": [{"id": "fixture-ticket",
                    "properties": {"subject": "CS-1042", "content": "fixture"}}]})
            return httpx.Response(200, json={"id": "fixture-bot", "object": "user", "type": "bot"})

        real = httpx.AsyncClient
        def mock_client(*args, **kwargs):
            return real(*args, transport=httpx.MockTransport(handler), **kwargs)

        with patch.object(r.httpx, "AsyncClient", side_effect=mock_client), \
             patch.object(r, "ATTEMPT_TIMEOUT", 0.05), patch.object(r, "BACKOFF", 0.001), \
             patch.object(settings, "default_scope", "read"), \
             patch.object(settings, "allowed_scopes", ["read"]):
            async with Client(mcp) as client:
                status = (await client.call_tool("status", {})).structured_content
                self.assertEqual(status["status"], "partial")
                self.assertFalse(status["complete"])
                self.assertEqual(status["missing_sources"], [failed])
                self.assertEqual(status["sources"][failed]["reason"], expected)
                for source in set(SOURCES) - {failed}:
                    self.assertTrue(status["sources"][source]["ok"])
                    before = calls[source]
                    name, args = TOOLS[source]
                    result = (await client.call_tool(name, args)).structured_content
                    self.assertTrue(result["ok"], result)
                    self.assertEqual(result["status"], "ok")
                    self.assertTrue(result["data"], result)
                    self.assertGreater(calls[source], before)
                name, args = TOOLS[failed]
                result = (await client.call_tool(name, args)).structured_content
                self.assertFalse(result["ok"])
                self.assertEqual(result["status"], "unavailable")
                self.assertEqual(result["reason"], expected)
                self.assertNotIn("DO_NOT_EXPOSE", str(result))
                if failure == 429:
                    self.assertGreater(result["retry_after"], 0)
                    self.assertEqual(calls[failed], 1)  # cooldown shared by tool and status


def case(source, failure, reason):
    async def test(self):
        await self.scenario(source, failure, reason)
    return test


for source in SOURCES:
    for failure, reason in [(429, "rate_limited"), ("timeout", "timeout"),
                            (500, "upstream_error"), (401, "auth_failed")]:
        setattr(TestMCPFailureIsolation, f"test_{source}_{failure}", case(source, failure, reason))


class TestIsolatedStartup(unittest.TestCase):
    def test_each_missing_token(self):
        root = Path(__file__).resolve().parents[1]
        script = '''
import asyncio
from fastmcp import Client
from mcp_server.config import settings
from mcp_server.main import mcp
import os
assert not getattr(settings, os.environ["MISSING_TOKEN_FIELD"])
async def main():
    async with Client(mcp) as client:
        tools = await client.list_tools()
        assert len(tools) >= 7
asyncio.run(main())
'''
        token_fields = ["github_token", "notion_token", "hubspot_token"]
        for missing in token_fields:
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as cwd:
                env = {k: v for k, v in os.environ.items() if k.lower() not in token_fields}
                env.update({"PYTHONPATH": str(root / "src"), "DEFAULT_SCOPE": "read",
                            "ALLOWED_SCOPES": '["read"]', "MISSING_TOKEN_FIELD": missing})
                env.update({f.upper(): "fake-test-token" for f in token_fields if f != missing})
                # Temporary cwd ensures the real .env cannot supply the missing token.
                result = subprocess.run([sys.executable, "-c", script], cwd=cwd, env=env,
                                        capture_output=True, timeout=20)
                self.assertEqual(result.returncode, 0, "Missing-token startup failed; inspect locally.")
