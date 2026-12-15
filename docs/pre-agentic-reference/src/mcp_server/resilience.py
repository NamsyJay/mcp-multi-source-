"""Bounded, source-local HTTP resilience for the single-user NexusPay MVP."""
import asyncio
import math
import time
from datetime import timezone
from email.utils import parsedate_to_datetime
from typing import Any, Awaitable, Callable

import httpx

ATTEMPT_TIMEOUT = 3.0
REQUEST_BUDGET = 7.0
SOURCE_BUDGET = 8.0
MAX_ATTEMPTS = 2
BACKOFF = 0.25
DEFAULT_RATE_COOLDOWN = 60

# Shared across status and tool client instances, within one server process.
_rate_until: dict[str, float] = {}


class SourceUnavailable(Exception):
    def __init__(self, source: str, reason: str, retry_after: int | None = None):
        self.source = source
        self.reason = reason
        self.retry_after = retry_after
        super().__init__(f"{source}: {reason}")

    def to_tool_result(self) -> dict:
        result = {"ok": False, "status": "unavailable", "source": self.source,
                  "reason": self.reason}
        if self.retry_after is not None:
            result["retry_after"] = self.retry_after
        return result


def success(source: str, data: Any) -> dict:
    return {"ok": True, "status": "ok", "source": source, "data": data}


def _number(value: str | None) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
        return number if math.isfinite(number) else None
    except (ValueError, TypeError):
        return None


def _retry_seconds(source: str, response: httpx.Response) -> int:
    value = response.headers.get("Retry-After")
    delay = _number(value)
    if delay is None and value:
        try:
            when = parsedate_to_datetime(value)
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            delay = when.timestamp() - time.time()
        except (ValueError, TypeError, OverflowError):
            pass
    waits = [] if delay is None else [delay]
    if source == "github" and response.headers.get("X-RateLimit-Remaining") == "0":
        reset = _number(response.headers.get("X-RateLimit-Reset"))
        if reset is not None:
            waits.append(reset - time.time())
    # If the server gives no usable delay, enforce a conservative local cooldown.
    return max(1, math.ceil(max(waits))) if waits else DEFAULT_RATE_COOLDOWN


def _rate_limited(source: str, response: httpx.Response) -> bool:
    if response.status_code == 429:
        return True
    if source == "github" and response.status_code == 403:
        # Inspect error text only for classification; never return it to a caller.
        return (response.headers.get("X-RateLimit-Remaining") == "0"
                or "Retry-After" in response.headers
                or "rate limit" in response.text.lower())
    return False


def _check_cooldown(source: str) -> None:
    remaining = _rate_until.get(source, 0.0) - time.monotonic()
    if remaining > 0:
        raise SourceUnavailable(source, "rate_limited", math.ceil(remaining))


async def request_json(source: str, token: str, method: str, url: str,
                       *, headers: dict, read: bool = False,
                       **kwargs: Any) -> Any:
    """Retry only explicitly declared reads. No inline retries for rate limits.

    Keep the caller's API path and payload intact. POST search operations can be
    declared read=True; mutations must never be declared reads.
    """
    if not token or not token.strip():
        raise SourceUnavailable(source, "auth_failed")
    attempts = MAX_ATTEMPTS if read else 1
    try:
        async with asyncio.timeout(REQUEST_BUDGET):
            async with httpx.AsyncClient(timeout=httpx.Timeout(ATTEMPT_TIMEOUT),
                                         follow_redirects=False) as client:
                for attempt in range(attempts):
                    _check_cooldown(source)
                    retryable = False
                    try:
                        async with asyncio.timeout(ATTEMPT_TIMEOUT):
                            response = await client.request(method, url,
                                                            headers=headers, **kwargs)
                    except (httpx.TimeoutException, TimeoutError):
                        reason, retryable = "timeout", True
                    except httpx.RequestError:
                        reason = "upstream_error"
                    else:
                        code = response.status_code
                        if _rate_limited(source, response):
                            delay = _retry_seconds(source, response)
                            until = time.monotonic() + delay
                            _rate_until[source] = max(_rate_until.get(source, 0), until)
                            _check_cooldown(source)
                        if code == 401:
                            raise SourceUnavailable(source, "auth_failed")
                        if code == 403:
                            raise SourceUnavailable(source, "permission_denied")
                        if code == 404:
                            raise SourceUnavailable(source, "not_found")
                        if 200 <= code < 300:
                            try:
                                return response.json() if response.content else {}
                            except ValueError:
                                raise SourceUnavailable(source, "upstream_error") from None
                        reason = "upstream_error"
                        retryable = 500 <= code < 600
                    if not retryable or attempt + 1 == attempts:
                        raise SourceUnavailable(source, reason)
                    await asyncio.sleep(BACKOFF * (2 ** attempt))
    except TimeoutError:
        raise SourceUnavailable(source, "timeout") from None
    raise SourceUnavailable(source, "upstream_error")


async def safe_source(source: str, operation: Callable[[], Awaitable[Any]]) -> dict:
    """One result per source; keep cancellation and process shutdown intact."""
    try:
        async with asyncio.timeout(SOURCE_BUDGET):
            return success(source, await operation())
    except SourceUnavailable as exc:
        return exc.to_tool_result()
    except TimeoutError:
        return SourceUnavailable(source, "timeout").to_tool_result()
    except Exception:
        # Never expose an exception body, credentials or stack trace to the model.
        # In production record a sanitised diagnostic/correlation ID separately.
        return SourceUnavailable(source, "upstream_error").to_tool_result()


async def gather_sources(operations: dict[str, Callable[[], Awaitable[Any]]]) -> dict:
    names = list(operations)
    values = await asyncio.gather(*(safe_source(name, operations[name]) for name in names))
    results = dict(zip(names, values))
    missing = [name for name, value in results.items() if not value["ok"]]
    return {"ok": not missing, "status": ("ok" if not missing else
            "unavailable" if len(missing) == len(names) else "partial"),
            "complete": not missing, "sources": results, "missing_sources": missing}
