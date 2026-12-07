import copy
from datetime import datetime, timezone
import unittest

import demo


class SyntheticDemoTests(unittest.TestCase):
    def setUp(self):
        self.fixtures = demo.load_json(demo.ROOT / "fixtures.json")
        self.now = datetime(2026, 12, 7, 12, tzinfo=timezone.utc)
        self.run_id = "42f353f7-a93b-4dd2-a049-deba3e491924"

    def test_records_are_labeled_correlated_and_preserve_raw_input(self):
        rows = demo.build_records(self.fixtures, self.run_id, self.now)
        self.assertEqual(len(rows), 10)
        for row, fixture in zip(rows, self.fixtures):
            self.assertIs(row["IsSynthetic"], True)
            self.assertEqual(row["DemoRunId"], self.run_id)
            self.assertEqual(row["RawData"]["finding"], fixture)
            self.assertLess(datetime.fromisoformat(row["TimeGenerated"]), self.now)
        high = [row for row in rows if row["Severity"] in {"High", "Critical"}]
        self.assertEqual(len(high), 2)
        self.assertEqual(high[0]["AssetId"], high[1]["AssetId"])

    def test_invalid_fixtures_fail_instead_of_generating_rows(self):
        cases = []
        missing = copy.deepcopy(self.fixtures)
        del missing[0]["id"]
        cases.append(missing)
        unlabeled = copy.deepcopy(self.fixtures)
        unlabeled[0]["description"] = "Real API finding"
        cases.append(unlabeled)
        cases.extend([[], [self.fixtures[0], self.fixtures[0]]])
        for fixtures in cases:
            with self.subTest(fixtures=fixtures):
                with self.assertRaises(ValueError):
                    demo.build_records(fixtures, self.run_id, self.now)

    def test_live_mode_is_rejected(self):
        config = demo.load_json(demo.ROOT / "config.example.json")
        config["noma"]["livePollingEnabled"] = True
        with self.assertRaises(ValueError):
            demo.check_mode(config)

    def test_public_placeholders_and_other_tables_are_rejected(self):
        config = demo.load_json(demo.ROOT / "config.example.json")
        with self.assertRaises(ValueError):
            demo.check_mode(config)
        for field in ("subscriptionId", "tenantId", "workspaceCustomerId"):
            config[field] = self.run_id
        demo.check_mode(config)
        config["table"] = "ProductionFindings_CL"
        with self.assertRaises(ValueError):
            demo.check_mode(config)

    def test_ingestion_endpoint_cannot_leak_token_to_other_hosts(self):
        for endpoint in [
            "http://demo.ingest.monitor.azure.com",
            "https://example.com",
            "https://demo.ingest.monitor.azure.com.example.com",
            "https://user:password@demo.ingest.monitor.azure.com",
            "https://demo.ingest.monitor.azure.com?redirect=example.com",
        ]:
            with self.subTest(endpoint=endpoint):
                with self.assertRaises(ValueError):
                    demo.ingestion_url(endpoint, "dcr-abc123")
        self.assertTrue(
            demo.ingestion_url("https://demo.ingest.monitor.azure.com/", "dcr-abc123")
            .endswith("?api-version=2023-01-01")
        )

    def test_synthetic_dcr_must_match_fixed_destination_and_tags(self):
        config = demo.load_json(demo.ROOT / "config.example.json")
        for field in ("subscriptionId", "tenantId", "workspaceCustomerId"):
            config[field] = self.run_id
        resource = {
            "kind": "Direct",
            "tags": {"workload": "noma-demo", "dataMode": "synthetic-only"},
            "properties": {
                "streamDeclarations": {"Custom-NomaDemoFindings_CL": {}},
                "dataFlows": [{
                    "streams": ["Custom-NomaDemoFindings_CL"],
                    "destinations": ["demoWorkspace"],
                    "outputStream": "Custom-NomaDemoFindings_CL",
                    "transformKql": "source | where IsSynthetic == true",
                }],
                "destinations": {"logAnalytics": [{
                    "name": "demoWorkspace",
                    "workspaceResourceId": (
                        "/subscriptions/{subscriptionId}/resourceGroups/{resourceGroup}"
                        "/providers/Microsoft.OperationalInsights/workspaces/{workspace}"
                    ).format(**config),
                }]},
            },
        }
        self.assertTrue(demo.validate_synthetic_dcr(resource, config))
        bad = copy.deepcopy(resource)
        bad["tags"]["dataMode"] = "production"
        with self.assertRaises(ValueError):
            demo.validate_synthetic_dcr(bad, config)
        bad = copy.deepcopy(resource)
        bad["kind"] = "Windows"
        with self.assertRaises(ValueError):
            demo.validate_synthetic_dcr(bad, config)
        bad = copy.deepcopy(resource)
        bad["properties"]["streamDeclarations"] = {}
        with self.assertRaises(ValueError):
            demo.validate_synthetic_dcr(bad, config)
        bad = copy.deepcopy(resource)
        bad["properties"]["dataFlows"][0]["destinations"] = ["demoWorkspace", "unexpected"]
        with self.assertRaises(ValueError):
            demo.validate_synthetic_dcr(bad, config)
        bad = copy.deepcopy(resource)
        bad["properties"]["dataFlows"][0]["transformKql"] = "source"
        with self.assertRaises(ValueError):
            demo.validate_synthetic_dcr(bad, config)

    def test_verification_rejects_duplicates_missing_and_non_synthetic_rows(self):
        rows = demo.build_records(self.fixtures, self.run_id, self.now)
        state = {
            "runId": self.run_id,
            "expectedRecords": len(rows),
            "expectedFindingIds": sorted(row["FindingId"] for row in rows),
            "expectedSeverities": dict(demo.Counter(row["Severity"] for row in rows)),
        }
        self.assertTrue(demo.validate_rows(rows, state))
        bad_marker = copy.deepcopy(rows)
        bad_marker[0]["IsSynthetic"] = False
        wrong_severity = copy.deepcopy(rows)
        wrong_severity[0]["Severity"] = "Low"
        for bad_rows in [rows[:-1], rows + rows[:1], rows[:-1] + rows[:1], bad_marker, wrong_severity]:
            with self.subTest(rows=bad_rows):
                self.assertFalse(demo.validate_rows(bad_rows, state))


if __name__ == "__main__":
    unittest.main()
