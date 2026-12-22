import json
from pathlib import Path
import unittest
from zipfile import ZipFile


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

    def test_queries_survive_standalone_readback(self):
        ui = self.load("NomaSecurityIssuesLogs_connectorDefinition.json")["properties"]["connectorUiConfig"]
        table = self.load("NomaSecurityIssuesLogs_Table.json")["name"]
        samples = ui.pop("sampleQueries")
        ui.pop("graphQueriesTableName")
        self.assertEqual(ui["graphQueries"][0]["baseQuery"], table)
        self.assertEqual(ui["dataTypes"][0]["name"], table)
        self.assertTrue(ui["dataTypes"][0]["lastDataReceivedQuery"].startswith(table + "\n"))
        self.assertNotIn("{{", json.dumps(ui))
        markdown = "\n".join(
            instruction["parameters"]["content"]
            for step in ui["instructionSteps"]
            for instruction in step["instructions"]
            if instruction["type"] == "Markdown"
        )
        examples = (ROOT / "queries.kql").read_text(encoding="utf-8")
        for sample in samples:
            query = sample["query"]
            self.assertTrue(query.startswith(table + "\n"))
            self.assertIn(f"```kql\n{query}\n```", markdown)
            self.assertIn(query, examples)

    def test_standalone_arm_uses_current_sources_and_opt_in_polling(self):
        path = ROOT.parents[1] / "docs/reference/noma-synthetic-demo/ccf-deployment/azuredeploy.json"
        template = json.loads(path.read_text(encoding="utf-8"))
        for kind in ("Table", "DCR", "PollerConfig", "connectorDefinition"):
            source = self.load(f"NomaSecurityIssuesLogs_{kind}.json")
            self.assertIn(source, template["variables"].values(), kind)
        parameters = template["parameters"]
        self.assertIs(parameters["pollingEnabled"]["defaultValue"], False)
        self.assertEqual(parameters["clientSecret"]["type"], "securestring")
        for key in ("clientId", "clientSecret"):
            self.assertEqual(parameters[key]["defaultValue"], "")
        self.assertNotIn("clientSecret", json.dumps(template["outputs"]))
        resources = {r["kind"]: r for r in template["resources"] if "kind" in r}
        self.assertEqual(resources["RestApiPoller"]["condition"], "[parameters('pollingEnabled')]")
        ui = resources["Customizable"]["properties"]["connectorUiConfig"]
        source_ui = self.load("NomaSecurityIssuesLogs_connectorDefinition.json")["properties"]["connectorUiConfig"]
        self.assertEqual(set(ui), set(source_ui) - {"graphQueriesTableName", "sampleQueries"})

    def test_zip_carries_both_connector_definitions_and_current_poller_and_dcr(self):
        package = ROOT / "Package"
        manifest = json.loads((ROOT / "Data/Solution_Noma.json").read_text(encoding="utf-8"))
        with ZipFile(package / f'{manifest["Version"]}.zip') as archive:
            expected = ("mainTemplate.json", "createUiDefinition.json")
            self.assertCountEqual(archive.namelist(), expected)
            for name in expected:
                self.assertEqual(json.loads(archive.read(name)), json.loads((package / name).read_bytes()))
            template = json.loads(archive.read("mainTemplate.json"))
        self.assertEqual(template["variables"]["_solutionVersion"], manifest["Version"])
        self.assertEqual(template["variables"]["dataConnectorCCPVersion"], manifest["DataConnectorCCFVersion"])
        resources = template["resources"]
        nested = [
            child for resource in resources
            for child in resource["properties"].get("mainTemplate", {}).get("resources", [])
        ]
        ui = self.load("NomaSecurityIssuesLogs_connectorDefinition.json")["properties"]
        for scope in (resources, nested):
            self.assertEqual([r["properties"] for r in scope if r.get("kind") == "Customizable"], [ui])
        poller = next(r["properties"] for r in nested if r.get("kind") == "RestApiPoller")
        source = self.load("NomaSecurityIssuesLogs_PollerConfig.json")[0]["properties"]
        for key in ("request", "paging", "response"):
            self.assertEqual(poller[key], source[key])
        dcr = next(r["properties"] for r in nested if "dataFlows" in r["properties"])
        source_dcr = self.load("NomaSecurityIssuesLogs_DCR.json")["properties"]
        for key in ("streamDeclarations", "dataFlows"):
            self.assertEqual(dcr[key], source_dcr[key])
        self.assertIn(poller["dcrConfig"]["streamName"], dcr["streamDeclarations"])
        table = next(r["properties"] for r in nested if r["type"].endswith("/tables"))
        self.assertEqual(table, self.load("NomaSecurityIssuesLogs_Table.json")["properties"])

    def test_solution_manifest_and_placeholder_metadata_exist(self):
        manifest = json.loads((ROOT / "Data" / "Solution_Noma.json").read_text(encoding="utf-8"))
        metadata = json.loads((ROOT / "SolutionMetadata.json").read_text(encoding="utf-8"))
        release_notes = (ROOT / "ReleaseNotes.md").read_text(encoding="utf-8")

        self.assertEqual(manifest["Name"], "Noma")
        self.assertEqual(manifest["Metadata"], "SolutionMetadata.json")
        self.assertRegex(manifest["Version"], r"^3\.\d+\.\d+$")
        self.assertIs(manifest["TemplateSpec"], False)
        self.assertEqual(manifest["Version"], metadata["version"])
        self.assertEqual(manifest["DataConnectorCCFVersion"], manifest["Version"])
        self.assertEqual(
            manifest["Data Connectors"][0],
            "Data Connectors/NomaSecurityIssuesLogs_ccf/NomaSecurityIssuesLogs_connectorDefinition.json",
        )
        self.assertIn("PLACEHOLDER", manifest["Author"])
        self.assertIn("placeholder", metadata["publisherId"])
        self.assertIn("PLACEHOLDER", metadata["support"]["name"])
        self.assertEqual(release_notes.splitlines()[2].split("|")[1].strip(), manifest["Version"])


if __name__ == "__main__":
    unittest.main()
