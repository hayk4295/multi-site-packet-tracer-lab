import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from topology import PlanError, reachable_hops, validate

HERE = Path(__file__).resolve().parent


class TopologyTest(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads((HERE / "plan.example.json").read_text(encoding="utf-8"))

    def run_cli(self, path, *options):
        return subprocess.run(
            [sys.executable, "-B", str(HERE / "topology.py"), str(path), *options],
            text=True, capture_output=True, timeout=5, check=False,
        )

    def test_json_cli_and_reverse_paths(self):
        result = self.run_cli(HERE / "plan.example.json", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(len(report["routes"]), 6)
        routes = {(r["from"], r["to"]): r for r in report["routes"]}
        self.assertEqual(routes["north", "west"]["next_hop"], "10.44.250.1")
        self.assertEqual(routes["west", "north"]["next_hop"], "10.44.250.5")
        self.assertEqual(routes["north", "west"]["hops"], 2)

    def test_add_link_reduces_hop_count(self):
        self.plan["links"].append({
            "sites": ["north", "west"], "subnet": "10.44.250.8/30",
            "interfaces": {"north": "10.44.250.9", "west": "10.44.250.10"},
        })
        report = validate(self.plan)
        route = next(r for r in report["routes"] if (r["from"], r["to"]) == ("north", "west"))
        self.assertEqual((route["hops"], route["next_hop"]), (1, "10.44.250.10"))

    def test_disconnected_site_rejected(self):
        self.plan["links"].pop()
        with self.assertRaisesRegex(PlanError, "disconnected from west"):
            validate(self.plan)

    def test_overlap_between_lan_and_link(self):
        link = self.plan["links"][0]
        link["subnet"] = "10.44.10.0/30"
        link["interfaces"] = {"central": "10.44.10.1", "north": "10.44.10.2"}
        with self.assertRaisesRegex(PlanError, "overlap: central LAN"):
            validate(self.plan)

    def test_gateway_must_not_be_broadcast(self):
        self.plan["sites"][0]["gateway"] = "10.44.10.255"
        with self.assertRaisesRegex(PlanError, "not a usable host"):
            validate(self.plan)

    def test_client_must_not_duplicate_gateway(self):
        self.plan["sites"][0]["clients"] = ["10.44.10.1"]
        with self.assertRaisesRegex(PlanError, "duplicate LAN address"):
            validate(self.plan)

    def test_parallel_link_is_rejected(self):
        self.plan["links"].append(self.plan["links"][0])
        with self.assertRaisesRegex(PlanError, "duplicate link"):
            validate(self.plan)

    def test_tie_breaks_by_neighbor_not_input_order(self):
        graph = {"a": {"c": "ip-c", "b": "ip-b"}, "b": {"d": "unused"},
                 "c": {"d": "unused"}, "d": {}}
        self.assertEqual(reachable_hops(graph, "a")["d"], ("b", "ip-b", 2))

    def test_bad_input_cli_has_no_partial_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.json"
            path.write_text('{"sites":[],"sites":[],"links":[]}', encoding="utf-8")
            result = self.run_cli(path, "--json")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("duplicate JSON key: sites", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_link_prefix_and_hosts(self):
        link = self.plan["links"][0]
        link["subnet"] = "10.44.250.0/29"
        with self.assertRaisesRegex(PlanError, "use a /30"):
            validate(self.plan)
        link["subnet"] = "10.44.250.0/30"
        link["interfaces"]["north"] = link["interfaces"]["central"]
        with self.assertRaisesRegex(PlanError, "duplicate link address"):
            validate(self.plan)


if __name__ == "__main__":
    unittest.main()
