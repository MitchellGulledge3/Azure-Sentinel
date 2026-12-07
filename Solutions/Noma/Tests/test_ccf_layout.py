import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "Data Connectors" / "NomaSecurityIssuesLogs_ccf"


class NomaCcfLayoutTests(unittest.TestCase):
    def load(self, name):
        return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))

    def test_standard_ccf_source_layout(self):
        definition = self.load("NomaSecurityIssuesLogs_connectorDefinition.json")
        poller = self.load("NomaSecurityIssuesLogs_PollerConfig.json")[0]
        dcr = self.load("NomaSecurityIssuesLogs_DCR.json")
        table = self.load("NomaSecurityIssuesLogs_Table.json")
        ui = definition["properties"]["connectorUiConfig"]

        self.assertEqual(definition["kind"], "Customizable")
        self.assertEqual(definition["name"], ui["id"])
        self.assertEqual(poller["kind"], "RestApiPoller")
        self.assertIn("PLACEHOLDER", ui["publisher"])
        self.assertEqual(ui["graphQueriesTableName"], "NomaIssues_CL")
        self.assertEqual(len(ui["sampleQueries"]), 2)
        def flatten_instructions(value):
            types = []
            if isinstance(value, dict):
                if "type" in value:
                    types.append(value["type"])
                for child in value.values():
                    types.extend(flatten_instructions(child))
            elif isinstance(value, list):
                for child in value:
                    types.extend(flatten_instructions(child))
            return types

        instruction_types = flatten_instructions(ui["instructionSteps"])
        self.assertIn("Textbox", instruction_types)
        self.assertIn("ConnectionToggleButton", instruction_types)
        self.assertIn("DataConnectorsGrid", instruction_types)
        self.assertIn("ContextPane", instruction_types)

        poller_properties = poller["properties"]
        self.assertEqual(poller_properties["dataType"], "NomaIssues_CL")
        self.assertEqual(poller_properties["paging"]["pagingType"], "NextPageToken")
        self.assertEqual(poller_properties["paging"]["pagingInfoPlacement"], "RequestBody")
        self.assertEqual(poller_properties["dcrConfig"]["streamName"], "Custom-NomaIssues")

        self.assertEqual(dcr["properties"]["streamDeclarations"]["Custom-NomaIssues"]["columns"][0]["name"], "id")
        self.assertIn("replace(", dcr["properties"]["dataFlows"][0]["transformKql"])
        self.assertEqual(table["name"], "NomaIssues_CL")

    def test_solution_manifest_and_placeholder_metadata_exist(self):
        manifest = json.loads((ROOT / "Data" / "Solution_Noma.json").read_text(encoding="utf-8"))
        metadata = json.loads((ROOT / "SolutionMetadata.json").read_text(encoding="utf-8"))
        release_notes = (ROOT / "ReleaseNotes.md").read_text(encoding="utf-8")

        self.assertEqual(manifest["Name"], "Noma")
        self.assertEqual(manifest["Metadata"], "SolutionMetadata.json")
        self.assertRegex(manifest["Version"], r"^3\.1\.[0-9]+$")
        self.assertRegex(manifest["DataConnectorCCFVersion"], r"^3\.1\.[0-9]+$")
        self.assertEqual(
            manifest["Data Connectors"][0],
            "Data Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_connectorDefinition.json",
        )
        self.assertIn("PLACEHOLDER", manifest["Author"])
        self.assertIn("placeholder", metadata["publisherId"])
        self.assertIn("PLACEHOLDER", metadata["support"]["name"])
        self.assertIn("| 3.1.4", release_notes)


if __name__ == "__main__":
    unittest.main()
