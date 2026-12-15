# NexusPay — Multi-Source MCP Integration

**Engineering journal | 10 December 2026**  
**Phase:** Enterprise data preparation, API integration and Python configuration  
**Status:** In progress — ready for local MCP startup testing

## 1. Business problem

Customer support teams need to combine information from disconnected enterprise systems before they can respond accurately to incidents. Customer impact is recorded in HubSpot, engineering findings in GitHub, and operational policies and runbooks in Notion. Manually switching between these systems increases investigation effort and the risk of inconsistent advice.

NexusPay simulates this environment using fictional business data. The aim is to provide an MCP-based interface through which an AI client can retrieve relevant evidence from all three sources and support grounded, policy-aware decisions. No measured business benefit or production deployment is claimed at this stage.

## 2. Architecture

```mermaid
flowchart TB
    A[MCP client / AI agent] <-->|STDIO| B[Python FastMCP server]
    B --> G[GitHub tools]
    B --> N[Notion tools]
    B --> H[HubSpot tools]
    B --> S[Status tool]
    G --> G1[Engineering repositories and issues]
    N --> N1[Knowledge base, policies and runbooks]
    H --> H1[Companies, contacts, deals and tickets]
```

The Python application repository is separate from the three GitHub engineering data repositories. The server retrieves remote records through REST APIs; local clones of those source repositories are unnecessary. This diagram reflects the existing entry point and intended data flows, not a verified end-to-end deployment.

## 3. Major milestones

| Workstream | Result | Evidence / verification status |
|---|---|---|
| HubSpot data preparation | Five companies, contacts, eight deals and eight support tickets imported | Imports reported complete; associations not fully verified |
| GitHub data preparation | Three engineering repositories and five open synthetic issues | Creation reported complete; raw issue retrieval output not recorded |
| Notion data preparation | Five runbooks, two policies and one integration guide | All eight native child pages returned by REST API |
| Notion authentication | Internal integration with read-only content capabilities | Bot identity returned successfully |
| Notion content retrieval | RB-003 returned as readable text | Terminal output verified |
| HubSpot authentication and retrieval | Service key configured with company, contact, deal and ticket read scopes | Completion indicated in walkthrough; raw responses not recorded |
| GitHub authentication and retrieval | Fine-grained PAT workflow, selected repositories and Issues read access | Completion indicated; raw responses not recorded |
| Python configuration | All three credential fields loaded through Pydantic Settings | Terminal output verified |
| MCP entry point | FastMCP entry point reviewed | Source inspected; server startup not yet executed |

### 3.1 Cross-source correlation keys

| Engineering issue | Repository | HubSpot ticket(s) | Notion runbook |
|---|---|---|---|
| PAY-047 | payment-api | CS-1042, CS-1047 | RB-003 |
| PAY-052 | payment-api | CS-1043 | RB-004 |
| WEB-019 | webhook-service | CS-1044, CS-1049 | RB-005 |
| DASH-011 | merchant-dashboard | CS-1045, CS-1048 | RB-006 |
| PAY-061 | payment-api | CS-1046 | RB-007 |

POL-001 provides customer escalation policy, POL-002 refund and customer communications policy, and DOC-001 the Payment API integration guide. Only RB-003 content was independently retrieved in the recorded terminal tests.

### 3.2 Source integration sequence

| Source | Authentication | Discovery / retrieval |
|---|---|---|
| Notion | Internal connection API token; read content; explicit knowledge base access | `GET /v1/users/me`, `POST /v1/search`, `GET /v1/blocks/{id}/children` |
| HubSpot | Service key; four CRM read scopes | `GET /crm/v3/objects/{companies,contacts,deals,tickets}` (one endpoint per object type) |
| GitHub | Fine-grained PAT; selected engineering repositories; Issues read | `GET /user`, `GET /repos/{owner}/{repo}/issues` |

The source-by-source approach isolates authentication, resource access, data representation and application-level bugs before introducing LLM orchestration.

## 4. Engineering problems and resolutions

### 4.1 Notion HTTP 401 — malformed authorization header

- **Symptom:** Notion returned `401 unauthorized` and required a correctly formatted Bearer authorization header.
- **Investigation:** Checked whether the Fish shell variable held a value without printing the credential.
- **Resolution:** Reloaded the API token into the shell and retried authentication.
- **Validation:** `GET /v1/users/me` returned the integration bot identity.
- **Lesson:** A reachable API is not proof of successful authentication. Test credentials independently before changing application code.

### 4.2 Notion document discovery — incorrect resource identifier

- **Symptom:** Searching for RB-003 returned no results; unfiltered search initially returned only two accessible pages.
- **Investigation:** Retrieved the knowledge base blocks and inspected a nested import-summary table. It contained page mentions, not actual child-page blocks. Extracted document identifiers, then compared the browser URL of the intended knowledge base against the resource ID used by the API command.
- **Root cause:** Two pages had the same display name but different unique resource IDs. The API was querying the import summary rather than the intended knowledge base.
- **Resolution:** Used the intended parent page and queried its unique ID.
- **Validation:** All eight expected child pages returned (8/8); direct block retrieval for RB-003 returned its readable contents.
- **Lesson:** Validate resource identity and actual content, not just HTTP success or a human-readable title. Page mentions do not themselves grant access to referenced resources.

### 4.3 Python configuration — missing required settings

- **Symptom:** Pydantic raised missing-field validation errors for credentials. Initially all three fields were missing; later only Notion and HubSpot remained missing.
- **Investigation:** Verified the project working directory, dotenv file location and parsed variable names without printing token values. A malformed GitHub value was suspected earlier but was not established as the final cause of the two remaining errors.
- **Root cause:** The dotenv file used `NOTION_API_KEY` and `HUBSPOT_API_KEY`, while the Settings model expected `NOTION_TOKEN` and `HUBSPOT_TOKEN`. Unrecognised entries were ignored because of `extra="ignore"`.
- **Resolution:** Renamed the two variables to match the application configuration contract.
- **Validation:** Imported the Settings instance successfully; all three token fields were non-empty and the configured access scope was read-only.
- **Lesson:** Inspect configuration contracts and input sources before refactoring. Exported shell variables can override dotenv values.

## 5. Security and governance

- Use scoped, read-only source credentials and restrict GitHub access to the three engineering data repositories.
- Store credentials in a local `.env` file, excluded from version control; commit only a placeholder-only `.env.example`.
- Confirm credential rotation where required and retest replacement credentials before startup. Rotation is not verified in this journal. Investigate Git history if secrets were ever committed.
- Avoid printing settings objects, token values or unsanitised validation errors. Consider `hide_input_in_errors=True` and `SecretStr` during hardening, taking care to update client code if secret types change.
- `DEFAULT_SCOPE=read` and `ALLOWED_SCOPES=["read"]` are configured. These are not evidence of actual tool-level enforcement; review access-control code and negative tests next.
- RB-003 explicitly states that refunds must not be promised or issued without approval. Engineering evidence must not override business policy.

## 6. Verified Python checkpoint

The existing application uses Pydantic Settings and `SettingsConfigDict(env_file=".env", extra="ignore")`.

The following terminal test returned successfully:

```text
GitHub: True
Notion: True
HubSpot: True
Notion version: 2025-09-03
Default scope: read
Allowed scopes: ['read']
```

This establishes configuration loading and non-empty credential fields, not credential validity or successful Python API requests.

The existing `src/mcp_server/main.py` initialises `FastMCP`, registers `github_tools`, `notion_tools`, `hubspot_tools` and `status`, then starts with `mcp.run(transport="stdio")`. No rewrite of the entry point is needed for the initial startup test.

The Settings class currently does not define `GITHUB_OWNER`, `GITHUB_REPOS` or `NOTION_PAGE_ID`. Determine whether the tool interfaces accept these as arguments or whether configuration needs to be extended. Do not assume they are loaded by Pydantic.

## 7. Resume checklist — next engineering session

Start from the project root with the existing virtual environment activated. Do not repeat data imports or rebuild the application.

- [ ] Confirm necessary credential rotations and that `.env` is not tracked by Git; validate replacement credentials using earlier REST API smoke tests.
- [ ] Check dependencies: `python -m pip check`.
- [ ] Check installed FastMCP version: `python -c 'from importlib.metadata import version; print(version("fastmcp"))'`.
- [ ] Start the server: `env PYTHONPATH=src python -m mcp_server.main`.
- [ ] Confirm startup without import/configuration errors; stop with Ctrl+C before launching a separate Inspector session.
- [ ] Verify Node.js and npx are available; use the MCP Inspector compatible with the installed environment.
- [ ] Discover tool schemas and invoke the status tool.
- [ ] Test individual read tools against Notion RB-003, GitHub PAY-047 and HubSpot CS-1042.
- [ ] Review access control; verify write/elevated-scope calls are denied without making real mutations.
- [ ] Test an independent source failure in a controlled test and confirm unaffected sources remain usable.
- [ ] Connect an MCP-capable AI client and execute the first cross-source business query.
- [ ] Record observed results, response latency, evidence references and remaining gaps.

Suggested local Inspector command (not yet executed):

```bash
env PYTHONPATH="$PWD/src" \
  npx -y @modelcontextprotocol/inspector \
  "$PWD/.venv/bin/python" -m mcp_server.main
```

The Inspector should launch the STDIO server itself. Verify its version and prerequisites if the command fails.

## 8. First end-to-end acceptance scenario

**Business question:** Oakfield Retail reports duplicate payment charges. What is the reported customer impact, what has engineering established, what does the runbook recommend, and can we issue a refund?

Expected evidence and behaviour:

- HubSpot CS-1042: report 12 orders with duplicate charges and pending reconciliation; do not invent transaction identifiers.
- GitHub PAY-047: identify the simulated concurrency/idempotency issue and patch-review status; do not claim a release or recovery is confirmed.
- Notion RB-003: confirm affected references/orders, ask the merchant to pause automatic retries if operationally safe, and reconcile with Payments Operations.
- Retrieve POL-002 before making any more specific refund-policy claim. RB-003 already prohibits promising or issuing refunds without approval.
- Clearly distinguish reported impact, confirmed engineering findings, pending work and unknowns. Include source identifiers or links where available.
- If a source fails, disclose the missing evidence rather than invent an answer. No unauthorised writes.

**Acceptance gate:** The client retrieves the required sources and produces a factually grounded, policy-compliant response. This test has not yet been run.

## 9. FDE reflection

Today I worked on the practical foundations of an enterprise AI integration rather than immediately building an agent. I prepared scattered data sources, configured scoped access, tested external APIs independently, investigated a resource-identity mismatch and resolved a Python configuration-contract error. I learned that successful authentication, resource discovery, content retrieval and application startup are distinct verification stages.

My next objective is to validate the existing MCP server through a deterministic client before adding LLM-based orchestration. I will keep the initial implementation simple, gather evidence of correctness and only then improve reliability, security and production readiness.

**Checkpoint:** Configuration validated. Existing MCP entry point reviewed. Next executable milestone: dependency check and local STDIO server startup.
