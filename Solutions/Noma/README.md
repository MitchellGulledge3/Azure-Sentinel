# Noma issues: CCF development connector

This directory contains an **actual CCF `RestApiPoller` configuration**, not the
manual synthetic ingestion demo. Its authentication, query, selected fields and
two-page traversal were exercised against an authorized Noma demo tenant on
2026-12-07. The same configuration was deployed to an approved Sentinel lab.
**Azure CCF itself ingested all 12 issues: 5 HIGH and 7 MEDIUM.** Exact IDs,
all nine mapped source fields, and all parsed timestamps matched the live API.
No manual ingestion was used. This is initial end-to-end verification, not
full production runtime qualification or solution certification.

The independent synthetic demo remains under
[`docs/reference/noma-synthetic-demo`](../../docs/reference/noma-synthetic-demo/README.md).
Real issues go to `NomaIssues_CL`, never `NomaDemoFindings_CL`.

## Files and data flow

| File | Purpose |
| --- | --- |
| `Data Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_connectorDefinition.json` | Sentinel connector definition and instructions |
| `Data Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_PollerConfig.json` | JWT login, GraphQL POST, response extraction and cursor pagination |
| `Data Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_DCR.json` | Input stream, field mapping and output stream |
| `Data Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_Table.json` | Destination table schema and retention |
| [`../../docs/reference/noma-synthetic-demo/ccf-deployment/main.bicep`](../../docs/reference/noma-synthetic-demo/ccf-deployment/main.bicep) | Standalone lab deployment outside the solution content tree |
| [`../../docs/reference/noma-synthetic-demo/ccf-deployment/azuredeploy.json`](../../docs/reference/noma-synthetic-demo/ccf-deployment/azuredeploy.json) | Compiled standalone ARM deployment; not a Content Hub solution package |
| `Tests/probe_api.py` | Read-only live contract probe; never ingests or stores credentials |
| `Tests/test_probe_api.py` | Focused contract-probe tests |
| `Tests/test_ccf_layout.py` | CCF UI/source/layout and placeholder manifest checks |
| `queries.kql` | Latest-observation and ingestion checks |

```text
Noma clientId + secret -> POST /auth -> accessToken
  -> CCF POST /graphql/v1 -> every issue page
  -> DCE -> DCR -> NomaIssues_CL -> Sentinel
```

The `JwtToken` auth configuration sends JSON keys `clientId` and `secret`,
extracts `$.accessToken`, and uses bearer authentication. Do not configure this
as OAuth client credentials with invented grant/scope parameters. Access and
refresh tokens are not deployment inputs.

## Verified collection semantics

The verified GraphQL `issues` field has policy, severity, environment and status
filters but **no timestamp filter or sort argument**. `PaginationContextInput`
accepts required integer `take` and optional string `cursor`. The collector uses
10 records per page, including a null cursor on the first request, then the
returned `endCursor` until `hasNextPage` is false. Both pages were tested.

This is a **full snapshot per poll**, not an incremental event feed.
`queryWindowInMin: 60` configures a 60-minute CCF query window; it does not add
filtering to the source or promise exact wall-clock scheduling. Replayed
observations and issue updates are expected. TimeGenerated records observation
time, while SourceCreatedAt preserves the source string and CreatedTime attempts
to parse its documented-in-this-tenant UTC representation. Monitor parsing
failures rather than assuming every future timestamp format is identical.

Use latest-observation queries to deduplicate. A missing issue in a later scan
does not establish deletion/resolution; snapshots are not transactional, and
there is no snapshot-completion marker. One connection per workspace is
supported by the fixed poller name. Multi-tenant use requires explicit tenant
identity in the schema and independent connector names before deployment.

The response configuration requires the selected `IssuesItemsResponse`
`__typename` success marker, so a GraphQL error response without valid data
cannot be accepted merely because its HTTP status is 200. The probe additionally
rejects **any** GraphQL `errors`, including partial data. CCF's behavior for
partial-data errors must be qualified separately: the success marker alone is
not a generic top-level `errors` validator. Do not release this configuration
until that failure mode and retry/checkpoint behavior have been demonstrated.

Initial Azure execution also verified traversal beyond the first ten-record
page: all twelve source IDs arrived. The three investigation queries returned
twelve latest-state rows, two severity groups, and zero unparsed source times.

Rate settings are deliberately conservative (one initial/paginated request per
second), not a claim about Noma's contractual rate limit. Three CCF retries are
configured. Validate actual 429/Retry-After handling and token reauthentication
after expiry in the Azure runtime.

## Local checks and read-only source verification

```bash
python3 -m unittest discover -s Solutions/Noma/Tests -v
az bicep build --file docs/reference/noma-synthetic-demo/ccf-deployment/main.bicep \
  --outfile docs/reference/noma-synthetic-demo/ccf-deployment/azuredeploy.json
```

Load `NOMA_CLIENT_ID` and `NOMA_CLIENT_SECRET` through an approved local secret
mechanism, then:

```bash
python3 Solutions/Noma/Tests/probe_api.py
```

The probe uses the actual poller request and auth settings, traverses every page
with a bounded page limit, fails on GraphQL errors, repeated cursors, duplicate
IDs or incomplete scans, and prints aggregate counts only. No raw customer
records, secrets or tokens are written. It is an API probe, not an emulator or
qualification of the Azure CCF paging engine.

## Standalone lab deployment

Use an explicitly approved Azure public-cloud subscription/resource group and
an existing Sentinel-enabled workspace. Deploy in the workspace region.
The standalone `azuredeploy.json` in `docs/reference/noma-synthetic-demo/ccf-deployment`
references the workspace rather than recreating it.

The template creates `NomaIssues_CL`, `dce-noma-issues`, `dcr-noma-issues` and
`NomaIssuesDefinition`. With explicit `pollingEnabled=true`, it also creates
the **live recurring collector** `NomaIssues`. It creates no hosting or role
assignments. The DCE is public-network reachable and Entra/RBAC protected.
Ingestion and retention incur charges; expected volume is the entire visible
issue inventory on every poll.

Before deploying, obtain target-owner approval, authenticate to the correct
tenant, and inspect ARM validation plus an incremental what-if. Do not modify
unrelated existing resources or deploy over name collisions. Supply the
`clientSecret` secureString through a Key Vault parameter reference or another
approved secure parameter channel, not a committed parameter file or shell
command argument. Required parameters:

| Parameter | Value |
| --- | --- |
| `workspaceName` | Existing Sentinel workspace |
| `location` | Workspace region |
| `clientId` | Noma API client ID |
| `clientSecret` | Secure Noma client secret |
| `pollingEnabled` | Default false; true explicitly starts live polling |

Deployments must use incremental mode. `pollingEnabled=false` does not stop or
delete a poller that already exists: ARM incremental mode retains omitted
resources. To stop collection, explicitly delete only the workspace-scoped
`Microsoft.SecurityInsights/dataConnectors/NomaIssues` resource, after approval.
Retain the table to preserve historical data unless its deletion is also approved.

This standalone definition is managed through ARM, not a packaged portal
Connect button. Verify the saved poller configuration, all-page ingestion,
fresh data, status updates across scans, GraphQL errors, 429s, token renewal,
deletion/reconnection and connector health in the actual Azure runtime.

## Publication gates

This is a development connector, **not a certified or published solution**.
Noma-approved logo, author/support details, publisher/offer metadata, solution
data manifest and release version are not fabricated here. Add those with the
owner before generating a Content Hub package.

Use the canonical repository
`.script/local-validation/build-and-validate.ps1` for scoped validation and
subsequent packaging, following `.github/instructions/packaging.instructions.md`.
Do not treat Bicep compilation, probe tests, missing/failed validation steps, or
a standalone ARM template as solution certification.

Current checks: ten contract/layout tests pass; the exact live request
completes both pages; Bicep emits the ARM JSON with BCP081 warnings for local
SecurityInsights type metadata. Server-side ARM validation succeeded. Before
deployment, read-only what-if showed five creates, no modifications or deletions.
The approved incremental deployment then succeeded and live CCF ingestion was
verified at 2026-12-07 18:04 UTC. The ingestion transform uses the supported
`replace()` function; `replace_string()` works in normal queries but was
rejected by the DCR transformation engine during the first deployment attempt.
Checkov ran in isolation but produced no applicable-check report for these
resource types, so it is not security assurance. V3.1 packaging has generated
3.1.3/mainTemplate and createUiDefinition artifacts, ARM-TTK passes 48/48,
TypeScript solution/playbook validation passes, and .NET Non-ASCII/KQL pass.
The final canonical rerun is validation-only on the committed diff.

Remaining acceptance gates are repeated-poll updates and recovery,
runtime token expiry/retry/error behavior, production volume and schema
review, Noma support/publisher approval, canonical solution packaging/validation,
and explicit authorization before an upstream PR or publication.
