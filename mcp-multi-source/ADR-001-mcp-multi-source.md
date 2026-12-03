# ADR-001: Multi-Source MCP Server for Enterprise Context

## Status
Accepted

## Date
2026-12-03

## Context
Forward Deployed Engineers frequently need to connect Claude (or other MCP clients) to multiple internal systems so that agents can answer questions and take actions across the real tools a team already uses.  

Typical enterprise environments contain:
- A structured system of record (CRM, ticketing, database)
- An unstructured knowledge store (Notion, Confluence, wiki)
- An action-oriented or code-related system (GitHub, Linear, Jira)

Building a single MCP server that talks to three real sources forces us to confront the problems that appear in production:
- Heterogeneous authentication
- Independent rate limits and failure modes
- The need for basic access control
- Clear degradation behavior when one source is unavailable

This project deliberately uses real third-party APIs rather than mocks so that authentication, rate limiting, and partial failure handling are exercised.

## Decision
We will build a single FastMCP-based server that exposes a curated set of tools over three real data sources:

1. **GitHub** – code, issues, and pull requests (action + structured metadata)
2. **Notion** – internal knowledge and documentation (unstructured / semi-structured)
3. **HubSpot** – CRM contacts and companies (structured system of record)

(The third source may be swapped for Linear, Jira, or a controlled Postgres database if HubSpot access is unavailable.)

### Key design choices

| Area                    | Choice                                      | Rationale |
|-------------------------|---------------------------------------------|---------|
| Framework               | FastMCP (Python)                            | Dominant, pragmatic, close to the official MCP Python SDK |
| Transport               | stdio (local) + optional Streamable HTTP    | stdio is the universal local default; HTTP enables remote use |
| Error model             | Per-source structured `SourceError`         | Allows the model to understand *which* system failed and why |
| Access control          | Simple scope-based gating (`read`/`write`/`admin`) | Demonstrates production thinking without over-engineering |
| Secret handling         | Environment variables / `.env`              | Standard, auditable, easy to rotate |
| Tool surface            | Small, intentional (≈6–10 tools)            | Reduces context bloat and forces clear tool design |
| Failure isolation       | Independent clients + try/except per tool   | One source being down must not crash the server |

## Consequences

### Positive
- Demonstrates the exact skill set listed in FDE job descriptions (MCP server development, multi-system integration, access control).
- Forces real-world friction (auth, rate limits, inconsistent error shapes).
- Produces a readable, maintainable codebase that can be handed to another engineer.
- Clear failure modes make the system safer for agent use.

### Negative / Trade-offs
- Three real APIs increase setup friction for anyone cloning the repo.
- Scope-based access control is coarse; real enterprises would usually want per-user identity and finer-grained permissions.
- FastMCP is an abstraction layer; teams that need maximum control may prefer the official low-level SDK.

### Mitigations
- Provide a thorough `.env.example` and step-by-step auth setup in the README.
- Document every failure mode and the exact tool response shape.
- Keep the access-control layer deliberately simple and well-commented so it can be replaced later.

## Alternatives Considered

1. **Three separate MCP servers**  
   Rejected for this project: increases operational complexity and hides the interesting routing/access-control problems that appear when one process owns multiple sources.

2. **Mock / static data sources**  
   Rejected: removes the authentic friction (auth, rate limits, partial failures) that the exercise is designed to surface.

3. **Full enterprise identity (OAuth per user + fine-grained RBAC)**  
   Deferred: valuable, but out of scope for a focused portfolio/project deliverable. The simple scope model already signals the right instincts.

## References
- Model Context Protocol specification
- FastMCP documentation
- Anthropic Forward Deployed Engineer job description (MCP server development as an explicit deliverable)