import json
import unittest
from unittest.mock import patch

import probe_api


def page(ids, cursor="", more=False):
    nodes = []
    for issue_id in ids:
        node = {field: "fixture" for field in probe_api.NODE_FIELDS}
        node.update(id=issue_id, severity="HIGH", status="OPEN")
        nodes.append({"node": node})
    return {
        "data": {"issues": {"items": {
            "__typename": "IssuesItemsResponse",
            "edges": nodes,
            "pageInfo": {"endCursor": cursor, "hasNextPage": more},
        }}}
    }


class NomaContractTests(unittest.TestCase):
    def setUp(self):
        self.poller = probe_api.load_poller()

    def collect(self, responses, max_pages=10):
        iterator = iter(responses)
        self.payloads = []
        self.pauses = []

        def send(url, payload, token):
            self.payloads.append(payload)
            return next(iterator)

        return probe_api.collect(self.poller, "test-token", max_pages, sender=send, pause=self.pauses.append)

    def test_multiple_pages_use_the_returned_cursor_and_stop(self):
        cursor = "opaque+/page=2"
        result = self.collect([page(["one"], cursor, True), page(["two"], "12")])
        self.assertEqual(result["issues"], 2)
        self.assertEqual(result["pages"], 2)
        self.assertEqual(self.pauses, [1])
        template = json.loads(self.poller["request"]["queryParametersTemplate"])
        self.assertEqual(self.payloads[0], template)
        self.assertEqual(template["variables"]["page"], {"take": 10})
        template["variables"]["page"]["cursor"] = cursor
        self.assertEqual(self.payloads[1], template)

    def test_empty_snapshot_is_successful_not_an_error(self):
        self.assertEqual(self.collect([page([])])["issues"], 0)

    def test_empty_terminal_page_accepts_null_cursor(self):
        empty = page([])
        empty["data"]["issues"]["items"]["pageInfo"]["endCursor"] = None
        records, cursor, more = probe_api.validate_page(empty)
        self.assertEqual(records, [])
        self.assertIsNone(cursor)
        self.assertFalse(more)

    def test_graphql_errors_reject_even_partial_data(self):
        response = page(["one"])
        response["errors"] = [{"message": "Test error"}]
        for value in [response, {"errors": [{"message": "Test error"}]}, {"data": None}]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                probe_api.validate_page(value)

    def test_late_partial_page_matches_ccf_marker_but_fails_probe(self):
        partial = page(["two"])
        partial["errors"] = [{"message": "partial response"}]
        response = self.poller["response"]
        marker = partial
        for key in response["successStatusJsonPath"].split(".")[1:]:
            marker = marker[key]
        self.assertEqual(marker, response["successStatusValue"])
        with self.assertRaisesRegex(ValueError, "GraphQL errors"):
            self.collect([page(["one"], "next", True), partial])
        self.assertEqual(len(self.payloads), 2)

    def test_malformed_envelopes_do_not_look_like_empty_snapshots(self):
        invalid = [None, [], {"data": {"issues": None}}]
        for errors in (None, {}, False, ""):
            invalid.append(dict(page([]), errors=errors))
        for field, value in (("edges", {}), ("edges", [None]), ("pageInfo", None),
                             ("pageInfo", {"hasNextPage": "false"}), ("__typename", "Error")):
            response = page([])
            response["data"]["issues"]["items"][field] = value
            invalid.append(response)
        for response in invalid:
            with self.subTest(response=response), self.assertRaises(ValueError):
                probe_api.validate_page(response)
        self.assertEqual(self.collect([dict(page([]), errors=[])])["issues"], 0)

    def test_blank_observation_keys_and_oversized_pages_fail(self):
        for field in ("id", "severity", "status"):
            response = page(["one"])
            response["data"]["issues"]["items"]["edges"][0]["node"][field] = " \t"
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "Missing issue"):
                self.collect([response])
        with self.assertRaisesRegex(ValueError, "more issues than requested"):
            self.collect([page([str(i) for i in range(11)])])

    def test_duplicate_ids_or_repeated_cursors_fail(self):
        for pages in [
            [page(["one", "one"])],
            [page(["one"], "10", True), page(["one"])],
            [page(["one"], "10", True), page(["two"], "10", True)],
        ]:
            with self.subTest(pages=pages), self.assertRaises(ValueError):
                self.collect(pages)

    def test_missing_cursor_or_wrong_types_fail(self):
        wrong_type = page(["one"])
        wrong_type["data"]["issues"]["items"]["edges"][0]["node"]["severity"] = None
        missing = page(["one"], more=True)
        del missing["data"]["issues"]["items"]["pageInfo"]["endCursor"]
        for value in [missing, page(["one"], " ", True), page(["one"], "", True),
                      page([], "10", True), wrong_type]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                probe_api.validate_page(value)

    def test_bounded_scan_cannot_report_incomplete_snapshot_as_complete(self):
        with self.assertRaisesRegex(ValueError, "Maximum page count"):
            self.collect([page(["one"], "10", True)], max_pages=1)
        self.assertEqual(self.pauses, [])

    def test_invalid_login_response_stops_before_querying_issues(self):
        credentials = {"NOMA_CLIENT_ID": "fixture", "NOMA_CLIENT_SECRET": "fixture"}
        with patch.dict("os.environ", credentials), patch("sys.argv", ["probe_api.py"]), \
                patch.object(probe_api, "post_json") as login, patch.object(probe_api, "collect") as scan:
            for result in (None, [], {}, {"accessToken": ""}, {"accessToken": "two words"}):
                login.return_value = result
                with self.subTest(result=result), self.assertRaisesRegex(ValueError, "accessToken"):
                    probe_api.main()
            scan.assert_not_called()

    def test_credentials_cannot_be_forwarded_to_an_arbitrary_host(self):
        with self.assertRaises(ValueError):
            probe_api.post_json("https://example.com/auth", {"secret": "fixture"})


if __name__ == "__main__":
    unittest.main()
