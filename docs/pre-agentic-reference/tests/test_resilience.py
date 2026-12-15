"""Shared HTTP-layer contract tests; no real network or credentials."""
import asyncio
import time
import unittest
from collections import Counter
from unittest.mock import patch

import httpx
from mcp_server import resilience as r

SOURCES = ("github", "notion", "hubspot")


class TestResilience(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        r._rate_until.clear()
        self.addCleanup(r._rate_until.clear)

    async def exercise(self, failed, failure, expected, expected_calls):
        calls = Counter()

        async def handler(request):
            source = request.url.host.split('.')[0]
            calls[source] += 1
            if source != failed:
                return httpx.Response(200, json={"record": source})
            if failure == "timeout":
                raise httpx.ReadTimeout("secret must not escape", request=request)
            if failure == "slow":
                await asyncio.sleep(1)
                return httpx.Response(200, json={"late": True})
            if failure == "github403":
                return httpx.Response(403, headers={"X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(int(time.time()) + 120)}, json={"message": "rate limit"})
            return httpx.Response(failure, headers={"Retry-After": "90"} if failure == 429 else {},
                                  json={"message": "secret must not escape"})

        real_client = httpx.AsyncClient
        def mock_client(*args, **kwargs):
            return real_client(*args, transport=httpx.MockTransport(handler), **kwargs)

        def operation(source):
            # Notion/HubSpot search is a semantically read-only POST.
            return lambda: r.request_json(source, "fake-token", "GET" if source == "github" else "POST",
                                           f"https://{source}.test/read", headers={}, read=True)

        with patch.object(r.httpx, "AsyncClient", side_effect=mock_client), \
             patch.object(r, "ATTEMPT_TIMEOUT", 0.03), patch.object(r, "BACKOFF", 0.001):
            result = await r.gather_sources({s: operation(s) for s in SOURCES})
            self.assertEqual(result["status"], "partial")
            self.assertFalse(result["complete"])
            self.assertEqual(result["missing_sources"], [failed])
            self.assertEqual(result["sources"][failed]["reason"], expected)
            self.assertEqual(calls[failed], expected_calls)
            for healthy in set(SOURCES) - {failed}:
                self.assertEqual(result["sources"][healthy]["data"], {"record": healthy})
                self.assertEqual(calls[healthy], 1)
            self.assertNotIn("secret", str(result))
            if expected == "rate_limited":
                self.assertGreater(result["sources"][failed]["retry_after"], 0)
                second = await r.safe_source(failed, operation(failed))
                self.assertEqual(second["reason"], "rate_limited")
                self.assertEqual(calls[failed], expected_calls)  # no early retry

    async def test_github_403_rate_limit(self):
        await self.exercise("github", "github403", "rate_limited", 1)

    async def test_github_permission_denied(self):
        await self.exercise("github", 403, "permission_denied", 1)

    async def test_missing_token_no_http(self):
        with patch.object(r.httpx, "AsyncClient", side_effect=AssertionError("Unexpected HTTP")):
            result = await r.safe_source("notion", lambda: r.request_json(
                "notion", "", "GET", "https://notion.test", headers={}, read=True))
        self.assertEqual(result["reason"], "auth_failed")

    async def test_write_not_retried(self):
        count = 0
        def handler(request):
            nonlocal count
            count += 1
            return httpx.Response(500)
        real = httpx.AsyncClient
        with patch.object(r.httpx, "AsyncClient", side_effect=lambda *a, **kw: real(
                *a, transport=httpx.MockTransport(handler), **kw)):
            result = await r.safe_source("hubspot", lambda: r.request_json(
                "hubspot", "fake", "POST", "https://hubspot.test/write", headers={}))
        self.assertEqual(result["reason"], "upstream_error")
        self.assertEqual(count, 1)

    async def test_retry_recovers(self):
        count = 0
        def handler(request):
            nonlocal count
            count += 1
            return httpx.Response(500) if count == 1 else httpx.Response(200, json={"id": "ok"})
        real = httpx.AsyncClient
        with patch.object(r.httpx, "AsyncClient", side_effect=lambda *a, **kw: real(
                *a, transport=httpx.MockTransport(handler), **kw)), patch.object(r, "BACKOFF", 0):
            result = await r.request_json("github", "fake", "GET", "https://github.test", headers={}, read=True)
        self.assertEqual(result, {"id": "ok"})
        self.assertEqual(count, 2)


def case(source, failure, reason, calls):
    async def test(self):
        await self.exercise(source, failure, reason, calls)
    return test


for source in SOURCES:
    for failure, reason, calls in [(429, "rate_limited", 1), ("timeout", "timeout", 2),
                                   ("slow", "timeout", 2), (500, "upstream_error", 2),
                                   (401, "auth_failed", 1)]:
        setattr(TestResilience, f"test_{source}_{failure}", case(source, failure, reason, calls))
