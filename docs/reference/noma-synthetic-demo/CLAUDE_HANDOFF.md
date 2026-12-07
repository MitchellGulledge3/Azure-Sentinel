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
Draft PR: https://github.com/MitchellGulledge3/Azure-Sentinel/pull/3
Reference branch: `reference/noma-synthetic-demo`
Reference commit: `58ee0c900a1c2c681ec64af19b40976c715fc1ba`
Reference directory: `docs/reference/noma-synthetic-demo/`

### Preflight: create your own implementation branch

Do not create or modify the personal reference fork unless the owner explicitly
asks you to. First verify the Noma-controlled fork and current base branch:

```bash
git remote -v
git status --short
gh auth status
gh repo view --json nameWithOwner,parent,defaultBranchRef
```

Create an implementation branch from the Noma fork's current, approved base
branch; do not assume `master` or `main` is the base. Add the personal reference
repository as a read-only remote and fetch the pinned reference snapshot:

```bash
git remote get-url copilot-reference >/dev/null 2>&1 ||
  git remote add copilot-reference https://github.com/MitchellGulledge3/Azure-Sentinel.git
git fetch copilot-reference reference/noma-synthetic-demo
git rev-parse copilot-reference/reference/noma-synthetic-demo
git cat-file -e 58ee0c900a1c2c681ec64af19b40976c715fc1ba^{commit}
git switch -c <noma-feature-branch> <fork-name>/<approved-base>
git checkout 58ee0c900a1c2c681ec64af19b40976c715fc1ba --
  Solutions/Noma
  Logos/noma-placeholder.svg
  docs/reference/noma-synthetic-demo/ccf-deployment
```

Stop and report the blocker if the Noma fork, base branch, remote, reference
branch or pinned commit is unavailable. Do not manufacture a repository URL,
base branch or PR target.

Start by reading the fetched reference `docs/reference/noma-synthetic-demo/`
files and the current implementation under `Solutions/Noma/`. Read
`Solutions/Noma/README.md`, the four canonical CCF JSON source artifacts,
`docs/reference/noma-synthetic-demo/ccf-deployment/main.bicep`,
`docs/reference/noma-synthetic-demo/ccf-deployment/azuredeploy.json`, and
`Solutions/Noma/Tests/probe_api.py`.

These files implement the verified source contract: JSON `clientId`/`secret`
login at `/auth`, `accessToken` bearer use at `/graphql/v1`,
`PaginationContextInput` with `take` and `cursor`, and traversal through
`data.issues.items.edges[*].node` until `hasNextPage=false`. They contain no
credentials. Initial all-page Azure CCF ingestion is verified; recurring
runtime behavior and publishing metadata remain. The separate
`docs/reference/noma-synthetic-demo/` directory is synthetic and must stay
separate from the real CCF implementation. Its schema and fixtures are fictional.
Do not copy it into production package data or route real API rows into
`NomaDemoFindings_CL`.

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

Do not assume timestamp filtering or incremental updates exist. The verified
`issues` API exposed no timestamp filter or sort argument, so the initial
collector is a full snapshot on each poll. If Noma confirms a production
incremental contract, document and test that contract first; otherwise preserve
snapshot semantics and do not describe snapshot replay as incremental collection.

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
updates, full-snapshot replay, late arrivals, restart/re-scan recovery,
GraphQL errors/partial data under HTTP 200, 429/Retry-After, transient/terminal
errors, malformed payloads and schema/transform type correctness.

In an explicitly approved lab, deploy the production path, collect known real
Noma test findings, and verify exact expected IDs, mapped fields and timestamps
in Sentinel. Demonstrate a second full-snapshot run and a restart without silent loss;
describe expected replay duplicates. If Noma provides a verified timestamp
filter and updated/deleted semantics, additionally demonstrate a second
incremental run and overlap/replay handling for that contract. Record sanitized
commands, outcomes and limitations. Verify the connector UI and health behavior
in the portal, not just ARM readback. Never substitute synthetic rows for live
proof.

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

Use the standard CCF source layout and one data-connector definition:

- `Solutions/Noma/Data/Solution_Noma.json`
- `Solutions/Noma/SolutionMetadata.json`
- `Solutions/Noma/ReleaseNotes.md`
- `Solutions/Noma/Data Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_connectorDefinition.json`
- `.../NomaSecurityIssuesLogs_PollerConfig.json`
- `.../NomaSecurityIssuesLogs_DCR.json`
- `.../NomaSecurityIssuesLogs_Table.json`

Replace every placeholder publisher, offer ID, support name/email/link,
first-publish date and logo before claiming an official or publishable package.
The existing `noma-placeholder.svg` is not Noma brand artwork. Do not commit it
as an official logo. If approved values or an approved logo are unavailable,
create a clearly marked draft PR in the Noma fork only; do not claim upstream,
Marketplace or Content Hub readiness.

For a real package after confirming the version bump and release note, run:

```bash
pwsh .script/local-validation/build-and-validate.ps1 \
  -SolutionName "Noma" \
  -VersionBump "<patch|minor|major>" \
  -ReleaseNotes "<specific Noma package change>"
```

Preserve `Package/3.x.y.zip`, `Package/mainTemplate.json`, and
`Package/createUiDefinition.json` generated by the tool. Do not hand-edit
generated package files or substitute them with the standalone deployment
template. Run a validation-only pass only through the canonical script if the
checked-out script supports `-SkipPackaging` and `-ValidationSkip`.

Review current contribution/onboarding requirements:

- https://learn.microsoft.com/azure/sentinel/create-custom-connector
- https://learn.microsoft.com/azure/sentinel/isv/create-codeless-connector
- https://learn.microsoft.com/azure/sentinel/sentinel-solutions
- https://github.com/Azure/Azure-Sentinel/wiki

Confirm the current Microsoft/partner onboarding, publisher ownership, support
and licensing requirements with the responsible owners. First prepare a clean draft PR in the Noma-controlled fork and target its
approved base branch. After Noma explicitly authorizes upstream submission,
prepare a separate clean draft PR from that fork to `Azure/Azure-Sentinel`.
Record the actual fork URL, source branch and PR URL; do not infer or fabricate
them. Include implementation scope, redacted live evidence, test and package
reports, operational limitations and reviewer steps. Do not merge or publish
without owner approval. A fork PR, an upstream PR, an upstream merge, and a
Marketplace/Content Hub release are separate milestones; Microsoft review,
certification and release processes cannot be guaranteed or bypassed by Claude.

Example fork-PR command after commit and push (replace every placeholder):

```bash
gh pr create \
  --repo "<noma-fork-owner>/Azure-Sentinel" \
  --base "<approved-base-branch>" \
  --head "<noma-feature-branch>" \
  --draft \
  --title "<draft implementation title>" \
  --body-file "<pr-body.md>"
```

Verify the returned PR URL, base/head/draft state and changed files. Do not
run `gh pr merge`, mark the PR ready for review, or open it against upstream
without explicit approval.

## Done criteria and final handoff

Deliver the implementation branch/PR, architecture decision with evidence,
verified API contract without secrets, deployment/operations guide, automated
test results, canonical package/validation report, redacted end-to-end live
evidence, and an owner-assigned submission/release checklist. Mark every blocked,
skipped or unverified item honestly. Do not say "published" until the approved
listing/version is actually available through the intended distribution path.
