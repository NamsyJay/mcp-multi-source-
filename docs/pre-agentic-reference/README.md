# Pre-agentic engineering checkpoint — 15 December 2026

This archive preserves the original recoverable engineering materials from the NexusPay project up to and including MCP security and reliability engineering. It deliberately excludes Gemini, Pydantic AI, agent orchestration, evaluations, observability and deployment work.

**Important:** This is a reference archive, not a runnable or released snapshot of the student's local workspace. The application files in the test branch were inspected on 15 December and are older than the locally tested implementation (including the older scope guard and client import paths). Do not run or deploy those older files as the final hardened implementation. Do not copy archived files blindly over a working checkout. The exact current source, access-control tests, adapters, tool registration code and local configuration must be synchronised from the student's workspace, reviewed and retested.

## Preserved material

- src/mcp_server/resilience.py — shared HTTP resilience implementation with 3/7/8-second deadlines, selective read retries, rate-limit cooldown, sanitised responses and concurrent partial results.
- src/mcp_server/clients/hubspot_tools.py — restored HubSpot client with contact and ticket operations.
- tests/test_resilience.py — 20 offline shared resilience tests.
- tests/test_mcp_failure_isolation.py — corrected MCP integration fixture and startup checks.
- tests/test_mcp_security.py — original three-test HubSpot security suite. This archived version predates the added status: ok response assertion; use the locally updated test when reproducing the regression baseline.
- failure-behaviour.md — original resilience documentation.
- journals/ — detailed initial integration and resilience engineering records.
- Repository root README.md and ADR-001-mcp-multi-source.md — project setup, architecture and design decisions already committed on the test branch.

The local test run on 14 December reported 46 tests in 7.189 seconds, with all 46 listed cases marked ok. This is the verified conversation evidence, not an execution of this reference archive. A live Inspector screenshot demonstrated Notion auth_failed with GitHub and HubSpot reachable and aggregate status partial. The student later confirmed the foundation was satisfactory for proceeding to agentic engineering; additional individual live outputs and any newer regression baseline have not been independently reviewed here.

## Next source-control action

From the local application checkout, review the exact staged changes, ensure no credentials or environment files are included, then commit only the pre-agentic application source and its tests. Push a dedicated checkpoint branch if the working branch contains agent changes or has diverged from the remote documentation commits. Preserve existing remote history; never force-push to resolve divergence. The actual local files are the authoritative source of the final tested implementation.

No real credentials, .env files, customer exports, raw diagnostic screenshots or virtual environments are part of this archive. The synthetic test references are not credentials. Production release gates remain separate from this learning checkpoint.
