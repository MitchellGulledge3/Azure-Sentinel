import copy
import unittest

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

        def send(url, payload, token):
            self.payloads.append(payload)
            return next(iterator)

        return probe_api.collect(self.poller, "test-token", max_pages, sender=send, pause=lambda _: None)

    def test_multiple_pages_use_the_returned_cursor_and_stop(self):
        result = self.collect([page(["one"], "10", True), page(["two"], "12")])
        self.assertEqual(result["issues"], 2)
        self.assertEqual(result["pages"], 2)
        self.assertIsNone(self.payloads[0]["variables"]["page"]["cursor"])
        self.assertEqual(self.payloads[1]["variables"]["page"]["cursor"], "10")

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

    def test_duplicate_ids_or_repeated_cursors_fail(self):
        for pages in [
            [page(["one", "one"])],
            [page(["one"], "10", True), page(["one"])],
            [page(["one"], "10", True), page(["two"], "10", True)],
        ]:
            with self.subTest(pages=pages), self.assertRaises(ValueError):
                self.collect(pages)

    def test_missing_cursor_or_wrong_types_fail(self):
        wrong_type = copy.deepcopy(page(["one"]))
        wrong_type["data"]["issues"]["items"]["edges"][0]["node"]["severity"] = None
        for value in [page(["one"], "", True), page([], "10", True), wrong_type]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                probe_api.validate_page(value)

    def test_bounded_scan_cannot_report_incomplete_snapshot_as_complete(self):
        with self.assertRaisesRegex(ValueError, "Maximum page count"):
            self.collect([page(["one"], "10", True)], max_pages=1)

    def test_credentials_cannot_be_forwarded_to_an_arbitrary_host(self):
        with self.assertRaises(ValueError):
            probe_api.post_json("https://example.com/auth", {"secret": "fixture"})


if __name__ == "__main__":
    unittest.main()
