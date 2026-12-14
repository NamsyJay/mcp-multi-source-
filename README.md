# NexusPay — Resilient Multi-Source MCP Server

A Python/FastMCP integration service exposing GitHub engineering issues, Notion operational knowledge and HubSpot customer records through a single Model Context Protocol (MCP) interface.

**Project status (14 December 2026):** Local MVP; resilience implementation and 46-test automated regression baseline completed. Live Notion credential-failure health check verified. Final live retrieval/recovery checks, two additional MCP write-guard tests and release review remain open.

**Repository synchronisation:** This README documents the locally tested implementation. The latest local resilience source and tests were not visible on the remote branch when this documentation was committed. Synchronise the application code before expecting the commands below to reproduce the recorded baseline. No production deployment, production availability or measured customer benefit is claimed.

## 1. Business problem and objective

A payment support team investigating an incident must combine customer impact from HubSpot, engineering findings from GitHub and approved operational guidance from Notion. Switching between those systems manually can delay investigations and lead to inconsistent advice. An AI client must distinguish unavailable evidence from a successful search with no matching records.

NexusPay models this workflow using synthetic payments-business data in real SaaS integrations. The application provides read-first access to the three sources, server-enforced permissions, bounded requests and explicit partial availability. The objective is to preserve useful evidence during dependency failures while preventing unauthorised actions. An LLM is not required to run or test the MCP service.

## 2. Architecture

```mermaid
flowchart TD
    A[MCP client or Inspector] <-->|STDIO| B[FastMCP server]
    B --> C[Server-controlled scope guard]
    C --> D[MCP tools / safe_source]
    C --> E[Status / gather_sources]
    D --> F[Provider clients]
    E --> F
    F --> R[Shared request_json policy]
    R --> G[GitHub REST API]
    R --> N[Notion REST API]
    R --> H[HubSpot REST API]
```

**Stack:** Python 3.12, FastMCP, HTTPX, asyncio, Pydantic Settings, unittest, HTTPX MockTransport and MCP Inspector. The server runs locally over STDIO; it is not an internet-facing or multi-tenant gateway.

| Component | Responsibility |
|---|---|
| `main.py` | Registers tools and starts the STDIO server. |
| `config.py` | Loads credentials, provider configuration and server-controlled access scope. |
| `access_control.py` | Checks the scope hierarchy and allowlist before tool execution. |
| `errors.py` | Application-level exceptions, including permission rejection. |
| `clients/` | Provider-specific paths, request payloads and response mapping. |
| `tools/` | MCP schemas, read/write guards and safe execution wrappers. |
| `resilience.py` | Timeouts, retry policy, rate-limit cooldowns, sanitised errors and concurrent source aggregation. |

```text
src/mcp_server/
├── main.py
├── config.py
├── access_control.py
├── errors.py
├── resilience.py
├── clients/
│   ├── github_tools.py
│   ├── notion_tools.py
│   └── hubspot_tools.py
└── tools/
    ├── github_tools.py
    ├── notion_tools.py
    ├── hubspot_tools.py
    └── status.py
tests/
├── test_access_control.py
├── test_mcp_security.py
├── test_resilience.py
└── test_mcp_failure_isolation.py
```

The application repository is separate from the GitHub repositories used as incident data sources. Client modules define API classes; tool modules import those classes and register MCP tools. Dependencies flow in one direction, not back from clients to tool registration.

## 3. Setup and authentication

### Prerequisites

- Python 3.12 (tested interpreter), a virtual environment and pip.
- Node.js/npm with npx for optional MCP Inspector.
- GitHub, Notion and HubSpot accounts for live smoke tests. Use synthetic data and least-privilege credentials.

From the application root, create a virtual environment if one does not exist:

```bash
python3 -m venv .venv
```

Activate it using the command appropriate for your shell:

```bash
# Bash / Zsh
source .venv/bin/activate
# Fish (use instead of the Bash command)
# source .venv/bin/activate.fish
```

Install from the dependency manifest. The remote test branch contains a pyproject.toml declaring FastMCP, HTTPX, pydantic-settings and python-dotenv. Use `python -m pip install -e .` if the checkout is installable, or `python -m pip install -r requirements.txt` if a requirements file is provided. Verify the local manifest and pin tested dependency versions before release.

```bash
python -m pip check
python -c 'from importlib.metadata import version; print(version("fastmcp"))'
```

### Configure the data sources

| Source | Authentication and resource preparation |
|---|---|
| GitHub | Use a fine-grained personal access token with read access to issues in selected synthetic engineering repositories. Confirm the credential can authenticate against /user. No local clones of data repositories are necessary. |
| Notion | Create an internal integration with read-content capability. Connect it to the intended knowledge-base page and verify child-page access. Use unique page IDs, not display names. |
| HubSpot | Create an app access token with the appropriate CRM read scopes for contacts and tickets. Import synthetic company/contact/deal/ticket records for the demo. |

Create a local .env or copy a placeholder-only .env.example if supplied:

```dotenv
GITHUB_TOKEN=
NOTION_TOKEN=
HUBSPOT_TOKEN=
GITHUB_API_BASE=https://api.github.com
HUBSPOT_API_BASE=https://api.hubapi.com
NOTION_VERSION=2025-09-03
DEFAULT_SCOPE=read
ALLOWED_SCOPES=["read"]
```

Fill token fields locally. The Notion version shown was used in earlier API verification; use the version validated by the current checkout. Variable names must match the Pydantic Settings contract. Environment overrides take precedence over .env values; launch from the repository root so the relative dotenv path resolves correctly.

Do not commit .env, credentials, raw request headers or sensitive customer data. Use read-only upstream credentials as defence in depth, not as a replacement for application-level access control. Revoke and rotate exposed credentials before publication. A missing or whitespace-only token is intentionally permitted at startup and returns auth_failed when the affected source is used.

### Run the server

```bash
env PYTHONPATH=src .venv/bin/python -m mcp_server.main
```

The STDIO process waits for MCP requests; it does not start an HTTP web server. Stop it with Ctrl+C before running a separate Inspector session.

```bash
npx -y @modelcontextprotocol/inspector \
  -e PYTHONPATH="$PWD/src" \
  "$PWD/.venv/bin/python" -m mcp_server.main
```

Open the Inspector URL printed in the terminal. Choose STDIO, Connect, Tools, List Tools, select status, and Run Tool with no arguments. Inspector launches its own server subprocess. Keep Inspector local; do not publish its authentication token or authenticated URL.

## 4. Available MCP capabilities

| Tool | Scope | Purpose |
|---|---|---|
| status | read | Concurrent reachability/authentication probes for all sources. |
| github_list_issues | read | Retrieve issues from owner/repo; exclude pull requests. |
| github_create_issue | write | Create an issue (denied in read-only mode). |
| notion_list_pages | read | Search accessible pages by title. |
| notion_list_child_pages | read | List child pages beneath a parent page ID. |
| notion_get_page_content | read | Retrieve readable top-level block content. |
| notion_create_page | write | Create a child page (denied in read-only mode). |
| hubspot_search_contacts | read | Search CRM contacts. |
| hubspot_search_tickets | read | Search support tickets. |
| hubspot_get_ticket | read | Retrieve a ticket by its CRM record ID. |
| hubspot_create_contact | write | Create a contact (denied in read-only mode). |

Tool registration and signatures are based on the reviewed local implementations; use Inspector discovery to confirm the current checkout. Lists are bounded, not exhaustive queries. Status probes are GitHub /user, Notion /users/me and HubSpot contacts with limit=1. Successful probes do not establish access to every business record or operation.

## 5. Security design

Every protected MCP operation uses require_scope() before executing the upstream operation. The effective scope is derived from server configuration, checked against the allowed scopes and the read < write < admin hierarchy. Invalid scope configuration and caller-supplied scope escalation are rejected. Neither a model nor a tool argument can grant itself write access.

```python
@mcp.tool()
@require_scope("read")
async def hubspot_search_tickets(query: str, limit: int = 10) -> dict:
    return await safe_source(
        "hubspot", lambda: client.search_tickets(query, limit=limit)
    )
```

SourceError handles application-level authorisation; SourceUnavailable represents provider/transport failures. The permission guard is outside safe_source() so a prohibited operation cannot be silently recast as a source outage. A rejected write must never reach the provider client request method.

The current security model is a single local server scope, not authenticated per-user RBAC. Each SaaS API independently enforces source-level permissions. Local framework diagnostics may show expected permission-denial traces; upstream failure envelopes do not expose raw provider response bodies or credentials.

## 6. Resilience engineering — design and trade-offs

### 6.1 Bounded execution

The shared request_json() helper is used by all three provider adapters. safe_source() imposes an outer operation deadline. The reviewed policy uses the following initial values:

| Control | Default |
|---|---:|
| HTTP attempt deadline | 3 seconds |
| Request budget, including retries/backoff | 7 seconds |
| Complete source operation budget | 8 seconds |
| Maximum read attempts | 2 (initial + one retry) |
| Maximum write attempts | 1 |
| Exponential backoff base | 0.25 seconds |
| Rate-limit cooldown when no usable header exists | 60 seconds |

These are local MVP defaults, not measured SLOs. Deadline layering avoids an indefinite wait even when a dependency responds slowly. The backoff formula is exponential, but the two-attempt cap means only one backoff interval occurs today. The application does not implement general retry storm control or jitter.

### 6.2 Retry policy based on operation semantics

Retry only explicitly classified reads after a timeout or HTTP 5xx response, within the budget. GitHub GETs are reads. Notion POST /search and HubSpot POST .../contacts/search and POST .../tickets/search are also reads, despite the POST verb. Creation endpoints are not retryable.

A timed-out write may already have committed upstream. Repeating it automatically could create duplicate records; reconcile the outcome before manually retrying. The current implementation does not provide exactly-once writes or idempotency keys. Generic non-timeout network failures and other HTTP errors are not automatically retried.

### 6.3 Rate limiting and sanitised errors

| Condition | Reason | Behaviour |
|---|---|---|
| Missing/whitespace token or HTTP 401 | auth_failed | No retry; missing token rejected before HTTP. |
| Ordinary HTTP 403 | permission_denied | No retry. |
| HTTP 404 | not_found | No retry. |
| HTTP 429 / rate-limit-related GitHub 403 | rate_limited | Return cooldown information; no inline retry. |
| Timeout | timeout | Retry eligible reads once. |
| HTTP 5xx | upstream_error | Retry eligible reads once. |
| Other request/response errors | upstream_error | Sanitised failure; no automatic retry. |

GitHub 403 classification checks quota headers and rate-limit indicators rather than treating every forbidden response as throttling. Retry-After (seconds or HTTP date) and GitHub reset metadata inform a per-source cooldown; when no usable delay is provided, a 60-second fallback applies. Cooldown timing uses a monotonic clock and is shared across client instances in one process. Already in-flight requests may reach the provider before throttling is observed. This is not a distributed rate limiter or circuit breaker.

Successful individual tools return:

```json
{"ok": true, "status": "ok", "source": "github", "data": []}
```

An empty array is a successful empty result, not an unavailable source. A throttled source returns, for example:

```json
{"ok": false, "status": "unavailable", "source": "github", "reason": "rate_limited", "retry_after": 90}
```

retry_after is the estimated number of seconds remaining in the local cooldown, based on available provider metadata or fallback policy. The wrapper catches unexpected ordinary exceptions and returns a generic error without exposing their contents; cancellation is preserved. Sanitised internal diagnostics and correlation IDs would help distinguish programming defects from upstream failures in a production version.

### 6.4 Failure isolation and partial availability

The status tool constructs and invokes each provider independently via gather_sources(). asyncio.gather() executes the guarded operations concurrently; each safe_source() produces its own result. A failure is represented as data rather than escaping and discarding successful results from other dependencies.

The following response reproduces the structure observed during the live Notion missing-credential exercise:

```json
{
  "ok": false,
  "status": "partial",
  "complete": false,
  "sources": {
    "github": {"ok": true, "status": "ok", "source": "github", "data": {"reachable": true}},
    "notion": {"ok": false, "status": "unavailable", "source": "notion", "reason": "auth_failed"},
    "hubspot": {"ok": true, "status": "ok", "source": "hubspot", "data": {"reachable": true}}
  },
  "missing_sources": ["notion"]
}
```

Aggregate status is ok when all sources succeed, partial when some succeed and unavailable when all fail. ok and complete mean all requested source operations succeeded, not merely that the server responded. Consumers must inspect individual results. A partial health result is not a complete business investigation, and even complete: true on status does not establish completeness of retrieved documents. Other business-level aggregation tools can reuse this pattern; the MVP does not implement an LLM-driven cross-source answer.

## 7. Testing and reproduction

### Automated regression baseline

Run from the project root with the virtual environment active and the latest local implementation:

```bash
python -m compileall -q src/mcp_server tests
env PYTHONPATH=src python -m unittest discover -s tests -v
```

To isolate a failure, use -p 'test_resilience.py' or -p 'test_mcp_failure_isolation.py' with the same discovery command.

**Recorded local run — 14 December 2026**

| Suite | Passed |
|---|---:|
| Access-control regression | 10/10 |
| MCP security | 3/3 |
| MCP failure isolation and startup | 13/13 |
| Shared resilience | 20/20 |
| **Total** | **46/46** |

All listed cases were marked ok; the terminal summary reported Ran 46 tests in 7.189s. That duration measures suite runtime, not provider response latency or production availability. Expected FastMCP permission-denial logs during security tests are not failed assertions.

| Simulated condition | GitHub | Notion | HubSpot |
|---|---|---|---|
| 401 | Pass | Pass | Pass |
| 429 | Pass | Pass | Pass |
| 500 | Pass | Pass | Pass |
| Timeout | Pass | Pass | Pass |
| Missing token at startup | Pass | Pass | Pass |

The first four rows are 12 MCP tests. Missing-token startup is one test containing three subcases. Failure tests use in-memory FastMCP clients and HTTPX MockTransport; they assert partial status, non-empty healthy-source reads, structured failed-source reads and absence of the fixture's raw error message. Rate-limit cases also check the cooldown prevents a second provider request. Startup subcases use a temporary working directory to prevent the real .env from masking the missing token; they test startup and tool discovery, not real external calls. The shared module suite additionally tests slow-response cancellation, retry recovery, GitHub 403 differentiation and the absence of automatic write retries.

The current regression fixture may require non-empty local tokens to reach mocked HTTP paths; it does not require live SaaS requests. Do not put real credentials into test fixtures. Explicit MCP-level GitHub and Notion write-denial tests were proposed as two additional cases; 48/48 is a target, not the recorded result.

### Live verification procedure

1. Start Inspector normally. Run status and expect all three sources to be reachable.
2. Read an actual GitHub issue list, HubSpot support ticket and Notion runbook/policy. Check meaningful content and the response envelope, not just ok: true.
3. Stop Inspector and restart with one intentionally disabled token (example below). Use a whitespace token because the tested Inspector CLI rejected -e NOTION_TOKEN=. The resilience module treats whitespace as missing before HTTP.

```bash
npx -y @modelcontextprotocol/inspector \
  -e PYTHONPATH="$PWD/src" \
  -e NOTION_TOKEN=" " \
  "$PWD/.venv/bin/python" -m mcp_server.main
```

4. Run status: expect partial, complete: false, and only Notion in missing_sources. Run two healthy-source read tools and one Notion read; the healthy reads should return real data and the disabled source should return auth_failed.
5. Repeat for GITHUB_TOKEN and HUBSPOT_TOKEN individually. Restart normally and verify recovery. These process-local overrides do not revoke credentials or edit .env.
6. For write-denial checks, use mocked client request methods and assert no upstream invocation; do not exercise real write endpoints for negative tests.

**Live evidence recorded:** Inspector screenshot shows Notion auth_failed, GitHub and HubSpot reachable and aggregate partial. This confirms degraded-mode health checks with real integrations. Evidence of all healthy reads, the other two disabled-source scenarios and final recovery has not been supplied; record those separately before marking the live gate complete.

## 8. Example business workflow — duplicate payments

Use synthetic ticket CS-1042 (Oakfield Retail), GitHub issue PAY-047 in payment-api, Notion runbook RB-003 and policy POL-002. Obtain the repository owner and Notion page IDs from your configured sources.

| Step | Tool / evidence | Decision supported |
|---|---|---|
| 1 | hubspot_search_tickets, query CS-1042; then hubspot_get_ticket using returned ID | Reported impact: 12 orders with duplicate charges after retries; reconciliation pending. |
| 2 | github_list_issues, repo owner/payment-api | Engineering investigation into concurrency/idempotency; patch in review, not a confirmed deployment. |
| 3 | notion_list_child_pages, then notion_get_page_content for RB-003 and POL-002 | Reconciliation guidance and approved refund/communications policy. |
| 4 | Evaluate source completeness | Identify unknowns and escalate if essential evidence is missing. Do not promise or issue refunds without approval. |

This is a proposed cross-source acceptance scenario, not a completed agent evaluation. The issue identifier is a synthetic correlation key, not necessarily the numeric GitHub issue ID. The current tool mapping may omit issue bodies; if only a title is returned, verify engineering details separately rather than assuming the fix or status. The workflow demonstrates why healthy source access is useful even when another dependency fails, and why missing policy evidence must not authorise a financial action.

## 9. Engineering journey and interview discussion

| Step | Problem investigated | Engineering decision / lesson |
|---|---|---|
| 1. Source onboarding | Fragmented customer, engineering and operational data | Created synthetic records with shared incident references; validated source authentication and retrieval separately. |
| 2. Authentication | Notion 401; duplicate knowledge-base titles | Checked Bearer configuration and unique resource IDs; verified eight child pages and RB-003 during initial API testing. |
| 3. Configuration | Pydantic missing fields from mismatched *_API_KEY vs *_TOKEN variables | Aligned environment names; checked interpreter and working directory without printing secrets. |
| 4. Runtime | ModuleNotFoundError: fastmcp | Corrected virtual environment; verified imports and MCP connectivity rather than rewriting working code. |
| 5. Access control | Potential caller-controlled scope escalation | Derived authority from server configuration; proved rejection before provider requests. |
| 6. Resilience | Independent dependency failure could disrupt client operations | Centralised deadlines, retry semantics, error classification and per-source cooldown. |
| 7. Integration debugging | Notion and HubSpot circular imports | Restored client definitions, separated registration code, corrected mock fixture shape and reran regression tests. |
| 8. Verification | A successful health probe alone is insufficient | Tested actual mocked MCP reads under failure, missing-token startup and live partial health. |

Key trade-offs to explain in interviews: why reads can be retried but ambiguous writes cannot; why POST searches are classified by semantics; why scope enforcement precedes resilience handling; why asyncio.gather() alone does not provide isolation without guarded operations; why missing evidence and an empty result differ; and why mock tests, health checks and live record retrieval prove different things.

For the longer dated investigation record, see the [initial integration journal](https://github.com/NamsyJay/fde-engineering-lab/blob/staging/docs/2026-12-10-nexuspay-engineering-journal.md) and [resilience engineering journal](https://github.com/NamsyJay/fde-engineering-lab/blob/staging/docs/2026-12-14-nexuspay-resilience-engineering.md). Those journals are maintained separately from the application repository.

## 10. Known limitations and release checklist

- Single-user local STDIO MVP; no per-user identity, tenant isolation or remote deployment hardening.
- Process-local cooldown and no persistent shared connection pool, distributed rate limiter, circuit breaker or production load/SLO measurement.
- Bounded search/list operations and Notion top-level retrieval; pagination and recursive block retrieval are incomplete. Some result types omit details. A complete status check does not imply exhaustive business evidence.
- No agent orchestration, LLM evaluations or Logfire integration yet. These are follow-on work, not prerequisites for the scoped resilience release.

- [x] Three provider clients and shared resilience layer implemented locally.
- [x] Recorded 46/46 automated regression tests and missing-token startup subcases.
- [x] Live Notion-disabled partial health response observed.
- [x] README and detailed engineering journal prepared.
- [ ] Synchronise latest local application source and tests with the remote repository.
- [ ] Record all-source live data retrieval, remaining degraded-mode checks and normal recovery.
- [ ] Add and run explicit GitHub/Notion MCP write-denial tests; rerun full suite.
- [ ] Verify dependency manifest, .env.example, credential rotation and ignored/untracked secrets; inspect Git history for exposures.
- [ ] Review README and ADR against the local checkout, commit reviewed changes and tag v1.0 only after remaining gates pass.

The final release should be described as a tested local MCP MVP, not a production-certified payment system. Business outcomes such as time saved, customer adoption and incident resolution rates require separate measurement.
