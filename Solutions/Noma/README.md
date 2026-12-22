# Noma Security issues for Microsoft Sentinel

**3.2.0 draft reference, CCF only.** Use the [solution package](Package/3.2.0.zip)
to evaluate the packaged connector or the [standalone ARM template](../../docs/reference/noma-synthetic-demo/ccf-deployment/azuredeploy.json)
for an isolated lab. Do not install both in the same workspace. Neither is an
approved release. Treat the rows as issue observations, not a complete inventory.

An earlier reference collected 12 live issues over two pages in a lab on
2026-12-07. That result does **not** qualify this revision. In particular,
test the new first request, the DCR row filter, failure recovery and the
portal experience before enabling recurring collection outside a lab.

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
| `Tests/test_ccf_layout.py` | CCF source, query fallback, standalone ARM and packaged ZIP checks |
| `queries.kql` | Latest-observation and ingestion checks |

```text
Noma clientId + secret -> POST /auth -> accessToken
  -> CCF POST /graphql/v1 -> every issue page
  -> DCE -> DCR -> NomaIssues_CL -> Sentinel
```

Use a dedicated API client for **one Noma tenant** with Posture Read
(`POSTURE_READ`). The `JwtToken` auth configuration sends JSON keys `clientId` and `secret`,
extracts `$.accessToken`, and uses bearer authentication. Do not configure this
as OAuth client credentials with invented grant/scope parameters. Access and
refresh tokens are not deployment inputs.

## What a poll means

The verified GraphQL `issues` field has policy, severity, environment and status
filters but **no timestamp filter or sort argument**. `PaginationContextInput`
accepts required integer `take` and optional string `cursor`. The first request
uses `{"variables":{"page":{"take":10}}}` with **no cursor key**. When
`pageInfo.hasNextPage` is true, `NextPageToken` must insert the opaque
`pageInfo.endCursor` at `$.variables.page.cursor` in the next POST body.
The next poll starts over; a cursor is not an incremental watermark.

Each poll **requests a full inventory**, not an incremental event feed.
`queryWindowInMin: 60` configures a 60-minute CCF query window; it does not add
filtering to the source or promise exact wall-clock scheduling. Replayed
observations and issue updates are expected. `TimeGenerated` records observation
time and `SourceCreatedAt` preserves the original creation time string. The
transform uses `replace()` to normalize the ` +0000 UTC` suffix seen in lab
responses before parsing `CreatedTime`. The earlier DCR deployment rejected
`replace_string()` even though ordinary KQL accepted it. An unparseable time
leaves `CreatedTime` null without discarding the observation. Monitor parsing
failures with [queries.kql](queries.kql).

Use latest-observation queries to deduplicate. A missing issue in a later scan
does not establish deletion/resolution; snapshots are not transactional, and
there is no snapshot-completion marker. Use only one connection per workspace,
even if the packaged UI allows more. The standalone poller has a fixed name
and the table does not distinguish Noma tenants.

### GraphQL errors and row quality

| Layer | What it checks | What it cannot establish |
| --- | --- | --- |
| [CCF response configuration](https://learn.microsoft.com/azure/sentinel/data-connector-connection-rules-reference#response-configuration) | `$.data.issues.items.__typename` must match `IssuesItemsResponse`. An error-only envelope lacks that marker. | HTTP 200 with both `data` and `errors` can still match. Three configured retries do not prove that a partial page will be retried. |
| [Ingestion transform](Data%20Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_DCR.json) | Each extracted `edges[*].node` needs a nonblank `id`, `severity` and `status`. No enum allowlist: `UNKNOWN` severity passes. | The DCR cannot see top-level errors, reject a valid-looking sibling, retry a page or roll back earlier pages. Filtered nodes do not appear in the table. |
| [Read-only probe](Tests/probe_api.py) | Rejects nonempty or malformed `errors`, wrong shapes, missing fields, oversized pages, overlapping IDs, unusable continuation cursors, loops and page-limit exhaustion. | This diagnostic does not run in CCF, ingest data or guarantee that a changing inventory returned every issue. |

The poller requests one initial and one paginated call per second, with a
60-second request timeout. These are separate limits, not a Noma service
guarantee. Budget for repeated full scans, retries and 30 days of Analytics
retention. Restrict workspace access: titles, URLs and IDs can identify assets.

### Connector page

The graph, data type, last-received query and both sample queries name
`NomaIssues_CL` directly. A standalone `2025-09-01` API readback omitted
`graphQueriesTableName` and `sampleQueries` but retained literal placeholders.
The standalone resource therefore sends only the supported UI fields. The
packaged definition keeps both authoring fields for clients that use them.
In either path, copy the two KQL examples from the Markdown instructions or
[queries.kql](queries.kql). A connected indicator alone does not imply fresh data.

## Local checks and read-only source verification

From the repository root, run the offline tests against the checked-in
artifacts. No Noma or Azure credentials are needed.

```bash
python3 -B -m unittest discover -s Solutions/Noma/Tests -v
```

After changing the connector sources, regenerate the standalone template
with `bicep build docs/reference/noma-synthetic-demo/ccf-deployment/main.bicep`
and rebuild the ZIP using the repository packaging instructions below.

For an authorized, live **read-only** source check, load `NOMA_CLIENT_ID` and
`NOMA_CLIENT_SECRET` through an approved local secret mechanism, then run:

```bash
python3 Solutions/Noma/Tests/probe_api.py
```

The probe uses the poller's GraphQL body, requests at most 100 pages by default
(`--max-pages` accepts 1 to 10000), and reports aggregate counts only. A clean
empty result is not a failure. A failed request stops the probe, not the live
connector. No API check substitutes for a CCF runtime test.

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
command argument.

| Parameter | Value |
| --- | --- |
| `workspaceName` | Existing Sentinel workspace |
| `location` | Workspace region |
| `clientId` | Required only for polling; displayed in the connection grid |
| `clientSecret` | Required only for polling; secure Noma client secret |
| `pollingEnabled` | Default false; true explicitly starts live polling |

Deployments must use incremental mode. `pollingEnabled=false` does not stop or
delete a poller that already exists: ARM incremental mode retains omitted
resources. To stop collection, explicitly delete only the workspace-scoped
`Microsoft.SecurityInsights/dataConnectors/NomaIssues` resource, after approval.
Retain the table to preserve historical data unless its deletion is also approved.

## Acceptance checks in an approved lab

1. Manage standalone connections through ARM. In a separate packaged test,
   exercise Add Connection, secret masking, client ID display, removal and
   reconnection. For each path, check the graph, last receipt and both queries
   in the portal. An ARM GET alone cannot establish rendering.
2. Compare a stable inventory of more than ten issues against one polling
   interval. Verify cursor insertion on page two, termination, exact unique
   IDs, all nine mapped fields and parsed times. Repeat after a status change
   and an empty result. Compare actual records, not just counts or `dcount()`.
3. Use controlled responses to exercise an HTTP 200 partial error on a later
   page, error-only results, repeated/missing cursors, token expiry, 429 with
   Retry-After, timeout and 5xx. Record retries, rows already written, connector
   diagnostics and recovery on the next scan. Do not assume all-or-nothing
   delivery. If complete-page rejection is required, keep polling disabled
   until a supported source signal or CCF behavior has been verified.
4. Check the DCR with empty and whitespace-only ID, severity and status values.
   Compare input, filtered and stored records; investigate unexplained gaps
   with connector diagnostics and DCR metrics. A failed parse should leave
   the original `SourceCreatedAt` available for investigation.

## Publication gates

This is a development connector, **not a certified or published solution**.
The logo, publisher and offer IDs, author, support details and first-publication
date are draft values. Replace them with approved values before submission.
The corrected placeholder publisher ID changes the package's solution ID.
Test in a clean workspace rather than assuming an in-place upgrade from 3.1.4.
Confirm API permissions, field nullability, ordering across scan changes,
rate limits and production volumes with Noma.

Use the canonical repository
`.script/local-validation/build-and-validate.ps1` for scoped validation and
subsequent packaging, following `.github/instructions/packaging.instructions.md`.
Do not treat Bicep compilation, probe tests, missing/failed validation steps, or
a standalone ARM template as solution certification.

Obtain separate approval before an upstream PR or publication.
