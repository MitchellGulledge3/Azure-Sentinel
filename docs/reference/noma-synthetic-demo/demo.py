#!/usr/bin/env python3
"""Manual synthetic Sentinel demo. Never contacts Noma or uses its dummy key."""

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid


ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".azure" / "demo-run.json"
FIELD_MAP = {
    "id": "FindingId",
    "title": "FindingTitle",
    "severity": "Severity",
    "status": "Status",
    "assetId": "AssetId",
    "assetName": "AssetName",
    "assetType": "AssetType",
    "owner": "Owner",
    "category": "Category",
    "description": "Description",
}


def load_json(path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def az_json(*arguments):
    result = subprocess.run(
        ["az", *arguments, "--only-show-errors", "-o", "json"],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Azure CLI failed without an error message.")
    return json.loads(result.stdout)


def check_mode(config):
    if config["mode"] != "synthetic-only" or config["noma"]["livePollingEnabled"] is not False:
        raise ValueError("This runner supports synthetic-only mode; live Noma polling is not implemented.")
    if config["table"] != "NomaDemoFindings_CL":
        raise ValueError("This demo requires its dedicated NomaDemoFindings_CL table.")
    if config["dcr"] != "dcr-noma-demo":
        raise ValueError("This demo requires the dedicated dcr-noma-demo DCR.")
    for field in ("subscriptionId", "tenantId", "workspaceCustomerId"):
        if uuid.UUID(config[field]).int == 0:
            raise ValueError("Configure a nonzero Azure identifier for " + field)


def validate_synthetic_dcr(resource, config):
    if resource.get("kind") != "Direct":
        raise ValueError("Refusing to ingest through a non-Direct synthetic DCR.")
    if resource.get("tags", {}).get("dataMode") != "synthetic-only":
        raise ValueError("Refusing to ingest through a DCR that is not tagged synthetic-only.")
    if resource.get("tags", {}).get("workload") != "noma-demo":
        raise ValueError("Refusing to ingest through an unrelated DCR.")
    properties = resource.get("properties", {})
    stream_name = "Custom-NomaDemoFindings_CL"
    streams = properties.get("streamDeclarations", {})
    if set(streams) != {stream_name}:
        raise ValueError("Synthetic DCR must declare exactly the dedicated synthetic stream.")
    flows = properties.get("dataFlows", [])
    if len(flows) != 1:
        raise ValueError("Synthetic DCR must contain exactly one data flow.")
    flow = flows[0]
    if (
        set(flow.get("streams", [])) != {stream_name}
        or flow.get("destinations") != ["demoWorkspace"]
        or flow.get("outputStream") != stream_name
        or flow.get("transformKql") != "source | where IsSynthetic == true"
    ):
        raise ValueError("Synthetic DCR data flow configuration is not exact.")
    expected_workspace_id = (
        "/subscriptions/{subscriptionId}/resourceGroups/{resourceGroup}"
        "/providers/Microsoft.OperationalInsights/workspaces/{workspace}"
    ).format(**config)
    destinations = properties.get("destinations", {}).get("logAnalytics", [])
    if len(destinations) != 1:
        raise ValueError("Synthetic DCR must contain exactly one workspace destination.")
    destination = destinations[0]
    if (
        destination.get("name") != "demoWorkspace"
        or destination.get("workspaceResourceId", "").lower() != expected_workspace_id.lower()
    ):
        raise ValueError("Synthetic DCR destination does not match the configured Sentinel workspace.")
    return True


def build_records(fixtures, run_id, now):
    if not fixtures:
        raise ValueError("The synthetic fixture list must not be empty.")
    records = []
    seen = set()
    for index, fixture in enumerate(fixtures):
        for field in FIELD_MAP:
            if not isinstance(fixture.get(field), str) or not fixture[field].strip():
                raise ValueError("Missing or invalid fixture field: " + field)
        if fixture["id"] in seen:
            raise ValueError("Duplicate fixture ID: " + fixture["id"])
        if not fixture["description"].startswith("SYNTHETIC:"):
            raise ValueError("Every fixture description must explicitly identify synthetic data.")
        if fixture["severity"] not in {"Critical", "High", "Medium", "Low", "Informational"}:
            raise ValueError("Invalid fixture severity: " + fixture["severity"])
        seen.add(fixture["id"])
        record = {target: fixture[source] for source, target in FIELD_MAP.items()}
        record.update(
            TimeGenerated=(now - timedelta(minutes=len(fixtures) - index)).isoformat(),
            DemoRunId=run_id,
            IsSynthetic=True,
            RawData={"source": "synthetic-fixture-not-noma-api", "finding": fixture},
        )
        records.append(record)
    return records


def get_token(config, resource):
    result = az_json(
        "account", "get-access-token",
        "--subscription", config["subscriptionId"],
        "--resource", resource,
    )
    if result["tenant"] != config["tenantId"]:
        raise RuntimeError("Azure token belongs to the wrong tenant; refusing to send data.")
    return result["accessToken"]


def post_json(url, payload, token, retry_propagation=False):
    body = json.dumps(payload).encode("utf-8")
    for attempt in range(6):
        request = urllib.request.Request(
            url, data=body, method="POST",
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        )
        try:
            # Do not forward the bearer token if an endpoint returns a redirect.
            class NoRedirect(urllib.request.HTTPRedirectHandler):
                def redirect_request(self, req, fp, code, msg, headers, newurl):
                    return None

            with urllib.request.build_opener(NoRedirect).open(request, timeout=60) as response:
                data = response.read()
                return json.loads(data) if data else None
        except urllib.error.HTTPError as error:
            retry_codes = {429}
            if retry_propagation:
                retry_codes.update({403, 404})
            if error.code not in retry_codes or attempt == 5:
                detail = error.read().decode("utf-8", errors="replace")
                raise RuntimeError("HTTP {}: {}".format(error.code, detail)) from error
            retry_after = error.headers.get("Retry-After")
            delay = int(retry_after) if retry_after and retry_after.isdigit() else 10 * (attempt + 1)
            print("HTTP {}; retrying after {}s.".format(error.code, delay), file=sys.stderr)
            time.sleep(delay)
    raise RuntimeError("Retry limit reached.")


def ingestion_url(endpoint, immutable_id):
    parsed = urllib.parse.urlsplit(endpoint)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(".ingest.monitor.azure.com")
        or parsed.username or parsed.password or parsed.query or parsed.fragment
        or parsed.port not in (None, 443)
        or parsed.path not in ("", "/")
        or not re.fullmatch(r"dcr-[a-fA-F0-9]+", immutable_id)
    ):
        raise ValueError("Unexpected Azure Monitor ingestion endpoint or DCR immutable ID.")
    return (
        endpoint.rstrip("/") + "/dataCollectionRules/" + immutable_id
        + "/streams/Custom-NomaDemoFindings_CL?api-version=2023-01-01"
    )


def ingest(config, records, run_id):
    previous = load_json(STATE) if STATE.exists() else None
    if previous and previous.get("status") == "posting":
        raise RuntimeError(
            "A previous POST has an unknown outcome. Run verify first; do not blindly resend."
        )
    resource_id = (
        "/subscriptions/{subscriptionId}/resourceGroups/{resourceGroup}"
        "/providers/Microsoft.Insights/dataCollectionRules/{dcr}"
    ).format(**config)
    dcr_resource = az_json(
        "resource", "show", "--subscription", config["subscriptionId"],
        "--ids", resource_id, "--api-version", "2023-03-11",
    )
    validate_synthetic_dcr(dcr_resource, config)
    dcr = dcr_resource["properties"]
    url = ingestion_url(dcr["endpoints"]["logsIngestion"], dcr["immutableId"])
    if len(json.dumps(records).encode("utf-8")) >= 1024 * 1024:
        raise ValueError("Demo exceeds the 1 MB API request limit.")
    token = get_token(config, "https://monitor.azure.com/")
    state = {
        "runId": run_id,
        "status": "posting",
        "dataMode": "synthetic-only",
        "startedAt": datetime.now(timezone.utc).isoformat(),
        "workspaceCustomerId": config["workspaceCustomerId"],
        "table": config["table"],
        "expectedRecords": len(records),
        "expectedFindingIds": sorted(record["FindingId"] for record in records),
        "expectedSeverities": dict(Counter(record["Severity"] for record in records)),
    }
    write_json(STATE, state)
    post_json(url, records, token, retry_propagation=True)
    state["status"] = "accepted-awaiting-query-verification"
    write_json(STATE, state)
    print("Azure accepted {} SYNTHETIC rows. Run ID: {}".format(len(records), run_id))
    print("Not yet verified in Sentinel. Run: python3 demo.py verify --wait-seconds 900")


def validate_rows(rows, state):
    actual_ids = [row["FindingId"] for row in rows]
    return (
        len(rows) == state["expectedRecords"]
        and sorted(actual_ids) == state["expectedFindingIds"]
        and all(row["IsSynthetic"] is True for row in rows)
        and all(row["DemoRunId"] == state["runId"] for row in rows)
        and dict(Counter(row["Severity"] for row in rows)) == state["expectedSeverities"]
    )


def verify(config, wait_seconds):
    state = load_json(STATE)
    if state["workspaceCustomerId"] != config["workspaceCustomerId"] or state["table"] != config["table"]:
        raise ValueError("Recorded run does not match the configured workspace/table.")
    run_id = str(uuid.UUID(state["runId"]))
    query = (
        config["table"] + "\n| where TimeGenerated > ago(7d)"
        + "\n| where DemoRunId == '" + run_id + "'"
        + "\n| project FindingId, Severity, IsSynthetic, DemoRunId"
    )
    token = get_token(config, "https://api.loganalytics.io")
    deadline = time.monotonic() + wait_seconds
    while True:
        response = post_json(
            "https://api.loganalytics.azure.com/v1/workspaces/"
            + config["workspaceCustomerId"] + "/query",
            {"query": query}, token,
        )
        if response.get("error"):
            raise RuntimeError("Log Analytics query error: " + json.dumps(response["error"]))
        tables = response.get("tables", [])
        if not tables:
            raise RuntimeError("Query returned no result table.")
        table = tables[0]
        columns = [column["name"] for column in table["columns"]]
        rows = [dict(zip(columns, row)) for row in table["rows"]]
        if validate_rows(rows, state):
            state.update(
                status="verified",
                verifiedAt=datetime.now(timezone.utc).isoformat(),
                verifiedRowCount=len(rows),
                verifiedSeverities=dict(Counter(row["Severity"] for row in rows)),
            )
            write_json(STATE, state)
            print(json.dumps(state, indent=2))
            return
        print("Visible: {}/{} matching run rows; verification pending.".format(len(rows), state["expectedRecords"]))
        if len(rows) >= state["expectedRecords"]:
            raise RuntimeError("Rows are present but IDs, severities, run ID, or synthetic markers do not match.")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError("Ingestion is not verified yet. Re-run verify after propagation.")
        time.sleep(min(30, remaining))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["render", "ingest", "verify"])
    parser.add_argument("--confirm", action="store_true", help="Approve writing synthetic rows to the configured demo table.")
    parser.add_argument("--wait-seconds", type=int, default=0, help="Maximum wait for query verification (0-1800).")
    parser.add_argument("--config", type=Path, default=ROOT / "config.json", help="Local Azure configuration (not needed for render).")
    args = parser.parse_args()
    if not 0 <= args.wait_seconds <= 1800:
        parser.error("--wait-seconds must be between 0 and 1800.")
    if args.command == "render":
        records = build_records(load_json(ROOT / "fixtures.json"), str(uuid.uuid4()), datetime.now(timezone.utc))
        print(json.dumps(records, indent=2))
        return
    config = load_json(args.config)
    check_mode(config)
    if args.command == "verify":
        verify(config, args.wait_seconds)
        return
    run_id = str(uuid.uuid4())
    records = build_records(load_json(ROOT / "fixtures.json"), run_id, datetime.now(timezone.utc))
    if not args.confirm:
        parser.error("ingest requires --confirm; this writes synthetic records to Azure.")
    else:
        ingest(config, records, run_id)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        print("ERROR: " + str(error), file=sys.stderr)
        sys.exit(1)
