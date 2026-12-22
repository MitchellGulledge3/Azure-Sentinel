#!/usr/bin/env python3
"""Read-only Noma contract probe using the actual CCF request configuration."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
POLLER_PATH = (
    ROOT
    / "Data Connectors"
    / "NomaSecurityIssuesLogs_ccf"
    / "NomaSecurityIssuesLogs_PollerConfig.json"
)
NODE_FIELDS = {
    "id", "title", "severity", "status", "createdAt",
    "environmentId", "policyId", "targetResourceType", "url",
}


def load_poller():
    return json.loads(POLLER_PATH.read_text(encoding="utf-8"))[0]["properties"]


def page_payload(poller, cursor=None):
    payload = json.loads(poller["request"]["queryParametersTemplate"])
    if cursor is not None:
        payload["variables"]["page"]["cursor"] = cursor
    return payload


def validate_page(response):
    if not isinstance(response, dict) or response.get("errors", []) != []:
        raise ValueError("Invalid GraphQL response or GraphQL errors; scan incomplete.")
    try:
        items = response["data"]["issues"]["items"]
        edges = items["edges"]
        page = items["pageInfo"]
    except (KeyError, TypeError):
        raise ValueError("Malformed GraphQL issue page.") from None
    if items.get("__typename") != "IssuesItemsResponse":
        raise ValueError("Unexpected issue response type.")
    if not isinstance(edges, list) or not isinstance(page, dict):
        raise ValueError("Invalid edges or pageInfo.")
    records = []
    for edge in edges:
        node = edge.get("node") if isinstance(edge, dict) else None
        if not isinstance(node, dict) or set(node) != NODE_FIELDS:
            raise ValueError("Unexpected issue fields.")
        if any(not isinstance(value, str) for value in node.values()):
            raise ValueError("Unexpected issue field types.")
        if any(not node[field].strip() for field in ("id", "severity", "status")):
            raise ValueError("Missing issue ID, severity or status.")
        records.append(node)
    if not isinstance(page.get("hasNextPage"), bool):
        raise ValueError("Unexpected pagination metadata.")
    more = page["hasNextPage"]
    end_cursor = page.get("endCursor")
    if end_cursor is not None and not isinstance(end_cursor, str):
        raise ValueError("Unexpected pagination metadata.")
    if more and (not records or not end_cursor or not end_cursor.strip()):
        raise ValueError("Pagination claims another page without records or a cursor.")
    return records, end_cursor, more


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post_json(url, payload, token=None):
    if url not in {"https://api.noma.security/auth", "https://api.noma.security/graphql/v1"}:
        raise ValueError("Refusing to send credentials or tokens to an unexpected endpoint.")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)
    try:
        with urllib.request.build_opener(NoRedirect).open(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        # Authentication responses may contain sensitive details; never log their bodies.
        raise RuntimeError("Noma API HTTP {}; no response body logged.".format(error.code)) from None


def collect(poller, token, max_pages, sender=post_json, pause=time.sleep):
    cursor = None
    cursors = set()
    ids = set()
    severities = Counter()
    total = 0
    for page_number in range(1, max_pages + 1):
        payload = page_payload(poller, cursor)
        response = sender(poller["request"]["apiEndpoint"], payload, token)
        records, next_cursor, more = validate_page(response)
        if len(records) > payload["variables"]["page"]["take"]:
            raise ValueError("API returned more issues than requested.")
        page_ids = [record["id"] for record in records]
        if len(set(page_ids)) != len(page_ids) or ids.intersection(page_ids):
            raise ValueError("Overlapping issue IDs: the snapshot may have changed during pagination.")
        ids.update(page_ids)
        total += len(records)
        severities.update(record["severity"] for record in records)
        if not more:
            return {"complete": True, "pages": page_number, "issues": total, "severities": dict(severities)}
        if next_cursor in cursors:
            raise ValueError("Repeated cursor; refusing a pagination loop.")
        cursors.add(next_cursor)
        cursor = next_cursor
        if page_number < max_pages:
            pause(1)
    raise ValueError("Maximum page count reached before snapshot completion.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-pages", type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.max_pages <= 10000:
        parser.error("--max-pages must be between 1 and 10000.")
    client_id = os.environ.get("NOMA_CLIENT_ID")
    secret = os.environ.get("NOMA_CLIENT_SECRET")
    if not client_id or not secret:
        parser.error("Set NOMA_CLIENT_ID and NOMA_CLIENT_SECRET through an approved local secret mechanism.")
    poller = load_poller()
    auth = poller["auth"]
    result = post_json(
        auth["TokenEndpoint"],
        {auth["userName"]["key"]: client_id, auth["password"]["key"]: secret},
    )
    token = result.get("accessToken") if isinstance(result, dict) else None
    if not isinstance(token, str) or not token or any(c.isspace() for c in token):
        raise ValueError("Authentication returned no usable accessToken.")
    print(json.dumps(collect(poller, token, args.max_pages), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        print("ERROR: " + str(error), file=sys.stderr)
        sys.exit(1)
