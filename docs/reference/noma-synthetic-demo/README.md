# Noma / Microsoft Sentinel: synthetic reference demo

**Draft reference only. Not a Noma API connector, official Noma solution, or
Content Hub package.** No Noma request is made. All findings and field mappings
are invented examples, not an asserted Noma API contract.

For the subsequent **actual CCF connector implementation**, see
[`Solutions/Noma`](../../../Solutions/Noma/README.md). Its request/auth/pagination
were exercised against the Noma demo API, and Azure CCF itself ingested all
twelve live issues with matching fields and timestamps in an approved lab.
The live CCF implementation is under `Solutions/Noma`; this directory remains
synthetic-only. Repeated-poll recovery, expiry/error behavior and publication
remain separate gates.

Use this to demonstrate the Sentinel ingestion and investigation experience,
then give [CLAUDE_HANDOFF.md](CLAUDE_HANDOFF.md) to Noma's implementer to build,
test, and prepare the real integration for submission.

## What this demonstrates

```text
Ten local synthetic fixtures -> manual Python runner
  -> Entra-authenticated Azure Monitor Logs Ingestion API
  -> Direct DCR -> NomaDemoFindings_CL -> Sentinel Logs
```

The Bicep also creates a clearly labeled Sentinel connector definition. Its
connectivity indicator means synthetic rows exist, **not** that Noma is connected.
There is no scheduled collector, CCF polling instance, hosting, credential
provisioning, or role assignment.

An earlier deployment of this design was verified in a demo workspace: ten exact
fixture IDs, all synthetic, with 1 Critical, 1 High, 4 Low, and 4 Informational
rows. All three KQL examples returned results. This portable copy removes the
original deployment identifiers; it must be deployed and verified in your own
target. Connector-definition ARM readback was checked; portal rendering was not.

## Run offline

Python 3 standard library only; no packages or Azure sign-in are needed:

```bash
cd docs/reference/noma-synthetic-demo
python3 -m unittest -v
python3 demo.py render
```

The two high-priority findings concern the same fictional support assistant.
Their correlation illustrates investigation, not proof of an attack sequence.

## Deploy to an existing Sentinel workspace

Use Azure CLI and Bicep, an existing Sentinel-enabled workspace in Azure public
cloud, and an authorized lab identity. The identity needs resource deployment
permissions, query access, and Monitoring Metrics Publisher on the DCR or an
inherited scope. This reference grants no permissions.

Copy `config.example.json` to ignored `config.json` and fill every placeholder.
The workspace customer ID is its GUID, not its ARM resource ID. No Noma key is
required; do not put one in this demo.

Set these shell variables from your approved target, not from copied example
values. `LOCATION` must match the workspace region.

```bash
export TENANT_ID='<your-tenant-id>'
export SUBSCRIPTION_ID='<your-subscription-id>'
export RESOURCE_GROUP='<existing-resource-group>'
export WORKSPACE_NAME='<existing-sentinel-workspace>'
export LOCATION='<workspace-region>'

az login --tenant "$TENANT_ID"
az bicep build --file infra/main.bicep
az deployment group validate --subscription "$SUBSCRIPTION_ID" \
  --resource-group "$RESOURCE_GROUP" --template-file infra/main.bicep \
  --parameters workspaceName="$WORKSPACE_NAME" location="$LOCATION"
az deployment group what-if --subscription "$SUBSCRIPTION_ID" \
  --resource-group "$RESOURCE_GROUP" --template-file infra/main.bicep \
  --parameters workspaceName="$WORKSPACE_NAME" location="$LOCATION"
```

Stop if the preview touches unrelated resources. This deployment is intended to
create only `NomaDemoFindings_CL`, `dcr-noma-demo`, and `NomaSyntheticDemo`.
These names are fixed: use a lab without conflicting resources. The existing
workspace is referenced, not recreated. Ingestion and 30-day Analytics retention
can incur charges. The ingestion endpoint is publicly reachable but Entra/RBAC
protected; private networking is outside this reference.

After approving the preview:

```bash
az deployment group create --subscription "$SUBSCRIPTION_ID" \
  --resource-group "$RESOURCE_GROUP" --name noma-synthetic-demo \
  --mode Incremental --template-file infra/main.bicep \
  --parameters workspaceName="$WORKSPACE_NAME" location="$LOCATION"
python3 demo.py ingest --confirm
python3 demo.py verify --wait-seconds 900
```

Ensure `config.json` names the same subscription, tenant, resource group and
workspace you just deployed. Successful POST acceptance alone is not successful
verification. Query propagation can take several minutes. If a POST's outcome
is unknown, the runner refuses blind resend: run verification first and
investigate before deleting any local run state.

The runner saves run state under ignored `.azure/`, keeps access tokens in
memory, rejects live polling, and uses a synthetic-only DCR transform.
It targets Azure public cloud endpoints only. Bicep may emit BCP081 for the
connector-definition API when local type metadata is unavailable; this is not
proof that deployment failed or passed. Use ARM validation and resource readback.

## Five-minute walkthrough

1. State that this is synthetic data and show the diagram above.
2. Show `demo.py render`, the fixture markers, and the verified run ID.
3. Open workspace Logs and run each query in [demo-queries.kql](demo-queries.kql)
   separately. Add `| where DemoRunId == "<verified-run-id>"` immediately after
   each table reference to isolate a single run.
4. Show the Critical/High findings on `demo-agent-support` and the preserved
   synthetic `RawData`.
5. Open the Claude handoff and agree on the live API contract and owner.

For Azure portal links, use
`https://portal.azure.com/#@<tenant-id>/resource/subscriptions/<subscription-id>/resourceGroups/<resource-group>/providers/Microsoft.OperationalInsights/workspaces/<workspace-name>/overview`
so the browser selects the intended tenant and subscription.

## What remains before publication

Noma must supply authorized access and the actual GraphQL/authentication contract.
Then implement and prove live collection, operational behavior, field mapping,
deployment UX, support ownership, and solution packaging. CCF compatibility is
an open decision, not a feature of this demo. The handoff includes acceptance
gates and an Azure Function alternative if the documented API exceeds CCF.

There is deliberately no `Solutions/Noma` manifest or generated package here.
Python tests and Bicep compilation are reference checks, not Sentinel solution
certification. Run the repository's canonical solution build/validation process
only after a real solution exists. No marketplace publication is implied.

After the lab, inspect and remove only the three demo resources if no longer
needed. Deleting a table removes its data; confirm ownership first. Do not delete
the shared workspace or resource group.
