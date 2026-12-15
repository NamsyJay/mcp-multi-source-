# NexusPay engineering journal — 14 December 2026

## Executive summary

Today I progressed NexusPay from three working enterprise API integrations to a resilient, access-controlled MCP service with a green automated regression baseline. The local Python/FastMCP application integrates GitHub engineering issues, Notion runbooks and policies, and HubSpot CRM/support records for a synthetic payments business. The objective is to continue providing trustworthy access to healthy sources when another dependency fails, rather than treating every outage as a total system failure.

**Evidence:** My local terminal reported 46 tests in 7.189 seconds, with every listed test marked `ok`. These are automated tests using controlled fixtures/mocked upstream responses, not evidence of live SaaS outages, production traffic, measured customer savings or production availability. The final post-change live smoke tests and release review are still outstanding.

## Scope and acceptance criteria

- Connect all three real source APIs through MCP.
- Enforce read/write boundaries using server-controlled configuration; callers must not be able to escalate privileges.
- Bound API calls and retry only eligible read operations.
- Classify upstream failures in a consistent, sanitised response.
- Detect rate limits, respect available retry/reset information and avoid repeatedly contacting a throttled dependency.
- Allow independent startup when one credential is missing.
- Return partial availability when a source fails; verify healthy source data retrieval through registered MCP tools.
- Document authentication, failure behaviour and limitations before releasing v1.0.

Circuit breakers, agent orchestration, LLM evaluations, Logfire, deployment infrastructure and multi-tenant identity are not part of this release gate.

## 1. Environment and application structure

The application runs in a Python 3.12 virtual environment with source imports via `PYTHONPATH=src`. A FastMCP import failure earlier today was traced to the virtual environment rather than the application logic. The STDIO entry point is `mcp_server.main`.

The layers are deliberately separate:

```text
src/mcp_server/
  main.py
  config.py
  access_control.py
  errors.py
  resilience.py
  clients/
    github_tools.py
    notion_tools.py
    hubspot_tools.py
  tools/
    github_tools.py
    notion_tools.py
    hubspot_tools.py
    status.py
tests/
  test_access_control.py
  test_mcp_security.py
  test_resilience.py
  test_mcp_failure_isolation.py
```

The client layer builds provider-specific requests and maps records. The MCP tool layer registers tools and applies authorisation and safe execution. The shared resilience module owns transport-level policy; it prevents duplicated and inconsistent error handling across providers.

## 2. Security and authorisation

The existing `require_scope()` decorator was hardened and regression-tested. Scope is derived from trusted server configuration, not from a model-provided tool argument. The read/write/admin hierarchy and allowlist are checked before protected operations. Invalid configured scopes, invalid required scopes and caller-supplied privilege escalation are rejected.

The application defaults to read-only access. Credentials are supplied through environment settings, not embedded in the tool schema. Missing credentials are permitted at configuration loading time so a single missing source does not block the entire server.

The security boundary remains outside `safe_source()`: a caller permission failure is an application authorisation rejection, not an upstream availability problem. Existing `SourceError` serves the application boundary; `SourceUnavailable` represents sanitised upstream failure conditions.

The final test output confirms 10 access-control regression tests and three MCP-level security tests. In particular, HubSpot contact creation is rejected in read-only mode, a caller-supplied scope argument is rejected by validation, and authorised reads remain available. The expected FastMCP warning and permission-denied traceback are negative test evidence; the tests themselves passed. Equivalent explicit MCP-level write-denial tests for GitHub and Notion remain a release check.

## 3. Shared resilience implementation

The shared `request_json()` adapter implements a bounded HTTP request policy. The design used a three-second per-attempt timeout, seven-second overall request budget, eight-second safe-source budget, at most two read attempts, one write attempt, a short capped backoff and a 60-second fallback cooldown when an upstream rate limit supplies no usable timing. These are initial local MVP policy values, not production-tuned SLOs. Review the checked-in source before treating the defaults as a versioned contract.

Read timeouts and server-side 5xx errors may be retried within the budget. Authentication failures, ordinary permission failures and writes are not automatically retried. A write timeout can mean that an upstream committed the change but the acknowledgement was lost: a caller must reconcile before manually attempting it again.

Rate-limit handling covers HTTP 429 and GitHub's rate-limit-related HTTP 403 separately from ordinary permission denial. Retry-After and GitHub reset metadata inform a process-local cooldown. The server returns the rate-limit state rather than blindly retrying or sleeping until a distant reset. A missing token fails before an HTTP request is sent.

Upstream errors are normalised into a model-friendly contract rather than exposing raw provider response bodies or credentials. Example success and failure shapes:

```json
{"ok":true,"status":"ok","source":"github","data":[]}
```

```json
{"ok":false,"status":"unavailable","source":"notion","reason":"timeout"}
```

A rate-limited result can include `retry_after` when available. The concurrent aggregate status response distinguishes complete, partial and unavailable results, and identifies missing sources. Consumers must inspect the status and completeness fields, not infer that unavailable evidence means no matching records.

## 4. Provider adapters and retry semantics

| Source | Read operations | Write operation |
|---|---|---|
| GitHub | GET /user and repository issues | POST create issue |
| Notion | GET /users/me, GET blocks, POST /search | POST /pages |
| HubSpot | GET contacts/ticket records, POST contacts/search and tickets/search | POST create contact |

A key learning: HTTP method is not enough to classify retry safety. Notion and HubSpot use POST for read-only search operations. The clients explicitly classify known search endpoints as read operations; creation endpoints remain non-retryable.

GitHub's client filters pull requests returned by the issues endpoint and maps the issue record. Notion's client searches accessible pages, lists child pages and retrieves top-level content. HubSpot's client searches contacts/tickets and retrieves tickets by record ID. All three clients delegate requests to the shared transport policy.

The tool modules apply `require_scope()` before `safe_source()`; the status tool uses `gather_sources()` with separately constructed client calls. This keeps dependency failures isolated and bounds concurrent execution without summing independent source deadlines.

## 5. Debugging and corrective actions

### Virtual environment

Observed `ModuleNotFoundError: No module named 'fastmcp'` when launching the server. Corrected the interpreter/virtual environment selection. Lesson: verify runtime and import paths before changing application code.

### Circular imports

During resilience integration, the similarly named Notion and HubSpot client and MCP tool files were confused. The test loader failed because `clients/notion_tools.py` attempted to import `NotionClient` from itself before initialisation. After restoration, the same problem surfaced in `clients/hubspot_tools.py`.

The remediation was to restore the client class implementations, keep provider transport logic in clients, and keep `register(mcp)`, tool decorators and imports of client classes in the tools directory. The subsequent successful full test run demonstrates that the import blocker was resolved. The naming collision is technical debt; renaming the client modules and adding an import smoke check would reduce the chance of recurrence. Avoid unnecessary refactoring before the current release.

### Test contract compatibility

The GitHub mock fixture needed to reflect fields actually consumed by the client, including the nested user login. The success response contract also gained `status: ok`, which must be reflected in exact MCP security assertions. Fixtures should match the interface under test rather than being weakened merely to pass a test.

## 6. Regression evidence

Command executed locally:

```bash
env PYTHONPATH=src python3 -m unittest discover -s tests -v
```

| Suite | Passing tests |
|---|---:|
| Access control | 10 |
| MCP security | 3 |
| MCP failure isolation and startup | 13 |
| Shared resilience | 20 |
| **Total** | **46** |

Elapsed time: **7.189 seconds** for this local run. This is test suite runtime, not an API latency benchmark.

### Failure isolation matrix

| Simulated condition | GitHub | Notion | HubSpot |
|---|---|---|---|
| 401 bad credentials | Pass | Pass | Pass |
| 429 rate limited | Pass | Pass | Pass |
| 500 upstream failure | Pass | Pass | Pass |
| Timeout | Pass | Pass | Pass |
| Missing credential at startup | Pass (subcase) | Pass (subcase) | Pass (subcase) |

Twelve MCP failure isolation tests exercised upstream failure and healthy-source retrieval; one startup test exercised three missing-token subcases. Startup subcases establish that the server starts and exposes its tools, not by themselves that real healthy API calls succeed without the missing credential.

The 20 shared resilience tests additionally cover GitHub 403 rate limiting vs ordinary permission denial, real asynchronous slow-response cancellation in the mock harness, transport timeout classification, no HTTP for missing credentials, recovery after retry and no retry for a write.

Selected terminal evidence (abridged, no secrets):

```text
test_each_missing_token ... ok
test_github_401 ... ok
test_github_429 ... ok
test_github_500 ... ok
test_github_timeout ... ok
test_hubspot_401 ... ok
test_hubspot_429 ... ok
test_hubspot_500 ... ok
test_hubspot_timeout ... ok
test_notion_401 ... ok
test_notion_429 ... ok
test_notion_500 ... ok
test_notion_timeout ... ok
test_mcp_privilege_escalation_denied ... ok
test_mcp_read_allowed ... ok
test_mcp_write_denied ... ok
test_github_403_rate_limit ... ok
test_github_permission_denied ... ok
test_missing_token_no_http ... ok
test_retry_recovers ... ok
test_write_not_retried ... ok
Ran 46 tests in 7.189s
```

All 46 listed cases in the supplied output are marked ok; the pasted output ends at the run summary rather than including the final unittest OK line.

## 7. Customer and FDE relevance

NexusPay simulates fragmented enterprise context: a customer ticket (HubSpot), the engineering investigation (GitHub) and an operational runbook/policy (Notion). For example, the synthetic CS-1042 duplicate-charge incident links to PAY-047 and RB-003. The workflow should never confuse a missing policy with permission to issue refunds or imply that a proposed engineering fix has already shipped.

The engineering value is not the number of APIs connected. It is the ability to make dependency failures visible, preserve healthy evidence, prevent unauthorised mutations and support an auditable decision under degraded conditions. These controls are foundational for a future AI agent, but no LLM or agent is required to validate the MCP layer.

Defensible portfolio statement: Engineered a Python/FastMCP server integrating GitHub, Notion and HubSpot with server-controlled authorisation, bounded timeouts, selective retries, rate-limit handling and partial availability; validated security and reliability with 46 passing automated tests.

## 8. Limitations and final release gate

- The tests inject failures rather than causing real provider outages. Final live read-only smoke checks against all three APIs are pending.
- Local STDIO and a single server-configured scope are not multi-tenant identity or per-user authorisation.
- Cooldown state is process-local; no distributed rate-limit coordination or circuit breaker.
- Notion retrieval is bounded to available top-level blocks; pagination and nested traversal are not fully implemented. Review completeness indicators; search/list results can be truncated. Do not claim exhaustive evidence.
- Retry policy and timeout values have not been load-tested or tuned to a measured production SLO.
- Prior credential exposure warrants rotation and verification; do not publish credentials, raw environment files or sensitive customer data.
- Explicit MCP-level Notion and GitHub write-denial checks, final README (authentication/failure behaviour), secret review and release tagging remain open.
- The application source lives in the local project; this journal records the supplied test output and reviewed code excerpts, not an independent review of a fully pushed application repository.

Next: run live read-only smoke tests, check denied writes safely with mocked clients, document response and failure contracts, rerun the complete regression suite, and review staged changes for secrets before publishing v1.0. No release claim until the gates are satisfied.

## Key takeaways

1. Resilience is a user-facing behaviour, not simply adding retries.
2. Retry safety is determined by operation semantics; POST searches can be safe and writes may be ambiguous after a timeout.
3. Fail closed for permissions and missing evidence, while preserving access to healthy sources.
4. Separate provider clients, MCP boundaries and shared transport policies.
5. Prove behaviour with controlled failures and regression tests; distinguish mocks, startup checks and live integration evidence.
6. Keep scope bounded and document technical debt instead of letting portfolio projects expand indefinitely.
