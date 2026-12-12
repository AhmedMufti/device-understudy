import json
from pathlib import Path
import subprocess
import sys
import unittest

from host.conform import load
from host.mutate import generate, killed, mutants, run
from host.pty import HOLDOUT

ROOT = Path(__file__).resolve().parents[1]
SER = ROOT / "evidence/conform/ser/raw.table"
CAPTURE = ROOT / "evidence/conform/mutate"


class MutationTests(unittest.TestCase):
    def setUp(self):
        self.table = load(SER)
        self.muts = mutants(self.table)

    def test_distinct_nonequivalent_mutants(self):
        self.assertEqual(len(self.muts), 47)
        for m in self.muts:
            self.assertNotEqual(run(self.table, m["witness"]), run(m["table"], m["witness"]))

    def test_integration_suite_score_and_generated_suite_kills_all(self):
        survivors = [m for m in self.muts if killed(self.table, m["table"], HOLDOUT) is None]
        self.assertEqual(len(survivors), 11)
        self.assertTrue(any(m["kind"] == "flush-refused" for m in survivors))
        _, chosen = generate(self.table, self.muts)
        self.assertTrue(all(killed(self.table, m["table"], chosen) for m in self.muts))

    def test_survivor_tables_are_servable(self):
        report = json.loads((CAPTURE / "report.json").read_text())
        for s in report["survivors"]:
            m = load(CAPTURE / s["table"])
            self.assertIsNone(killed(self.table, m, report["suite"]))
            self.assertIsNotNone(killed(self.table, m, [s["witness"]]))

    def test_archived_live_runs_caught_every_survivor(self):
        log = (CAPTURE / "full.log").read_text()
        self.assertIn("generated suite caught 11/11", log)

    def test_cli_exit_codes(self):
        cli = lambda *a: subprocess.run([sys.executable, "-m", "host.mutate", str(SER), *a],
                                        cwd=ROOT, capture_output=True, text=True).returncode
        self.assertEqual(cli(), 1)
        report = json.loads((CAPTURE / "report.json").read_text())
        self.assertEqual(cli("--suite", ",".join(report["generated"])), 0)


if __name__ == "__main__":
    unittest.main()
