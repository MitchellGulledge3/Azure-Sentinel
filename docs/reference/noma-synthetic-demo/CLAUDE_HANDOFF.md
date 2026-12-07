# Copy/paste prompt for Noma's implementer

Paste the prompt below into Claude Code in an authorized Azure-Sentinel checkout.
Provide API access through an approved local secret mechanism, not in this prompt.

**Implementation update:** actual CCF JSON and a standalone ARM deployment now
exist under [`Solutions/Noma`](../../../Solutions/Noma/README.md). Read that
directory first. The exact configured authentication and two-page request were
tested against the demo API, and Azure CCF itself ingested all 12 issue IDs with
matching fields and timestamps. Production expiry/retry/error qualification and
publication remain. Continue from that implementation rather than rebuilding from the
synthetic demo. The verified original `issues` API supports snapshots, not
timestamp-based incremental collection.

---

You are helping Noma build a supported Noma Security integration for Microsoft
Sentinel and prepare its publication submission. Implement working code, tests,
deployment instructions, and submission artifacts; do not stop at an architecture
proposal. Be explicit about blocked prerequisites and never report unverified
live behavior or publishing success.

## Starting reference

Repository: https://github.com/MitchellGulledge3/Azure-Sentinel

Branch: `reference/noma-synthetic-demo`

Reference directory: `docs/reference/noma-synthetic-demo/`

Start by reading its `README.md`, `demo.py`, `test_demo.py`, `fixtures.json`,
`demo-queries.kql`, and `infra/main.bicep`. This is a draft reference in a personal
fork, not an upstream submission or an official Noma release. Use the branch/PR
as reference, but base production work on an approved, up-to-date branch in a
Noma-controlled fork; do not carry unrelated personal-fork changes upstream.

Then read `Solutions/Noma/README.md`, its four CCF JSON source artifacts,
`docs/reference/noma-synthetic-demo/ccf-deployment/main.bicep`,
`docs/reference/noma-synthetic-demo/ccf-deployment/azuredeploy.json` and
`Solutions/Noma/Tests/probe_api.py`.
Those files implement the subsequently verified source contract: JSON
`clientId`/`secret` login at `/auth`, `accessToken` bearer use at `/graphql/v1`,
`PaginationContextInput` with `take` and `cursor`, and traversal through
`data.issues.items.edges[*].node` until `hasNextPage=false`. They deliberately
contain no credentials. Initial all-page Azure CCF ingestion is verified;
production runtime qualification and publishing metadata remain.

The separate synthetic reference demonstrates manual ingestion through a Direct DCR into
`NomaDemoFindings_CL`, plus a labeled connector definition and investigation
queries. It does NOT implement Noma authentication, API calls, pagination,
incremental collection, a scheduled collector, a live CCF instance, or a
publishable solution. Its schema is fictional. It is not evidence that a
production connector works. Keep it synthetic and separate from real data.

## 1. Establish the verified API contract

Read repository instructions (`AGENTS.md`, `CLAUDE.md`, `.github/` instructions
where present) and current Microsoft connector guidance before editing.
Noma AI-SPM uses GraphQL; do not assume REST or invent an OpenAPI definition.
Authenticated documentation starts at https://docs.noma.security/api-documentation.

Use the verified development contract described above as the starting point.
Confirm the supported production contract with Noma and obtain the remaining
facts below, then verify them with authorized requests. Do not guess fields,
URLs, credentials, authentication headers, or server behavior:

- Supported product/event scope, exact endpoint, API version and tenant scope.
- Authentication/token issuance, required permissions, expiry and rotation.
- Executable GraphQL query, variables, response schema and sanitized examples.
- Pagination cursor/offset semantics, ordering, page limit, and termination.
- Created/updated timestamp filters, time zone, precision, stable tie-breaker,
  late-arriving records, updates/deletes and historical backfill behavior.
- Finding identifiers, severity/status enums, asset/owner identifiers, sensitive
  fields, response-size limits, timeouts, rate limits and Retry-After semantics.

Request only redacted examples in conversation. Load secrets through approved
environment/secret storage, redact logs, and never commit credentials, capability
URLs, real customer payloads or personalized deployment state. If access is
blocked, clearly separate offline work from live acceptance still outstanding.

## 2. Choose the simplest supported collection architecture

Evaluate the actual documented API against current Codeless Connector Framework
(CCF) capabilities: GraphQL POST bodies/variables, authentication, paging,
incremental filtering, GraphQL error detection, checkpoints and retry behavior.
Support the decision with current documentation and an executable spike.
Do not treat HTTP POST support alone as proof that GraphQL collection works.

Prefer CCF only when the complete contract is expressible and tested. If not,
implement a scheduled Azure Function collector using managed identity for Azure
Monitor Logs Ingestion, a DCR/custom table, and approved secret storage for Noma
credentials. Explain the specific CCF limitation and reuse supported repository
patterns. Do not force unsupported behavior into a template.

Handle GraphQL HTTP 200 `errors` and partial `data` explicitly. Never advance
checkpoints past unprocessed/failed pages. Define bounded retries/backoff for
429/transient failures, pagination loop protection, durable checkpointing,
restart/replay behavior, overlap windows and duplicate handling. Logs Ingestion
does not supply application-level exactly-once delivery: document the chosen
at-least-once semantics and any query-side deduplication by stable ID/update time.
Do not claim exactly-once ingestion.

## 3. Implement the supported solution

Create the real solution under the repository-approved `Solutions/` layout with
Noma-approved names, publisher, logo, support contacts, metadata and license.
Use a distinct production table/stream; never route real API data into
`NomaDemoFindings_CL` or remove the reference's synthetic markers.

Map actual documented fields to stable types. Preserve source timestamps and
stable finding/asset IDs, handle nulls/enums/schema changes explicitly, and
document any selected raw-payload retention and privacy implications. Provide
useful investigation queries based on the verified schema; avoid invented
attack semantics or unsupported ATT&CK claims.

Include reproducible deployment/configuration and troubleshooting instructions,
least-privilege permissions, credential rotation, collector health signals,
cost/retention expectations, backfill/recovery and scoped cleanup. Connector
health must reflect real collection, not the presence of reference fixtures.
Request explicit target/permission approval before cloud writes; never guess
which subscription or workspace to use.

## 4. Prove behavior, not just template syntax

Add focused tests for the actual implementation, using redacted contract
fixtures. Cover successful and failed authentication, token expiry, multiple
pages and termination, empty results, duplicate/replayed findings, same-timestamp
updates, incremental windows, late arrivals, restart/checkpoint recovery,
GraphQL errors/partial data under HTTP 200, 429/Retry-After, transient/terminal
errors, malformed payloads and schema/transform type correctness.

In an explicitly approved lab, deploy the production path, collect known real
Noma test findings, and verify exact expected IDs, mapped fields and timestamps
in Sentinel. Demonstrate a second incremental run and a restart without silent
loss; describe any expected replay duplicates. Record sanitized commands,
outcomes and limitations. Verify the connector UI and health behavior in the
portal, not just ARM readback. Never substitute synthetic rows for live proof.

## 5. Package, submit, and distinguish submission from publication

Read the current `.github/instructions/packaging.instructions.md` and applicable
metadata/data/query/release-note instructions. Confirm the release/version
choice with the owner. Use the canonical
`.script/local-validation/build-and-validate.ps1` entry point for solution
packaging and validation, with required release notes and parameters supported
by the checked-out version. Give its required pre-run notice and preserve the
complete report between `[REPORT_START]` and `[REPORT_END]`. Do not replace it
with ad-hoc validators, suppress failing checks, edit protected tooling, or label
skipped checks as passed. Report missing tooling as a blocker.

Review current contribution/onboarding requirements:

- https://learn.microsoft.com/azure/sentinel/create-custom-connector
- https://learn.microsoft.com/azure/sentinel/isv/create-codeless-connector
- https://learn.microsoft.com/azure/sentinel/sentinel-solutions
- https://github.com/Azure/Azure-Sentinel/wiki

Confirm the current Microsoft/partner onboarding, publisher ownership, support
and licensing requirements with the responsible owners. Prepare a clean draft
PR from Noma's fork to `Azure/Azure-Sentinel` only when Noma explicitly authorizes
that submission. Include implementation scope, redacted live evidence, test and
package reports, operational limitations and reviewer steps. Do not merge or
publish without owner approval. An upstream PR, its merge, and a Marketplace /
Content Hub release are separate milestones; Microsoft review, certification
and release processes cannot be guaranteed or bypassed by Claude.

## Done criteria and final handoff

Deliver the implementation branch/PR, architecture decision with evidence,
verified API contract without secrets, deployment/operations guide, automated
test results, canonical package/validation report, redacted end-to-end live
evidence, and an owner-assigned submission/release checklist. Mark every blocked,
skipped or unverified item honestly. Do not say "published" until the approved
listing/version is actually available through the intended distribution path.
