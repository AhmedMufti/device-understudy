import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from host.sim import Bench
from host.understudy import rehearse


class JudgeTests(unittest.TestCase):
    def test_offline_entry_point(self):
        with TemporaryDirectory() as folder:
            cmd = [sys.executable, "-m", "host.understudy", "judge", "--output", folder]
            proc = subprocess.run(cmd, text=True, capture_output=True, timeout=15)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report, = Path(folder).glob("judge-*/report.txt")
            text = report.read_text(encoding="utf-8")
            self.assertIn(text.strip(), proc.stdout)
            self.assertIn("A table      read=4 bytes=b'BLUE' POLLIN=0", text)
            self.assertIn("B table      read=4 bytes=b'GOLD' POLLIN=0", text)
            self.assertIn("Verdict  PASS", text)

    def test_missing_revision_change_fails_and_records_queries(self):
        with TemporaryDirectory() as folder, patch("host.understudy.Bench", side_effect=lambda _: Bench()):
            path = Path(folder)
            passed, report = rehearse(path)
            self.assertFalse(passed)
            self.assertIn("matched the B workflow unexpectedly", report)
            log = [json.loads(line) for line in (path / "A.queries.jsonl").read_text().splitlines()]
            self.assertIn(f"queries/rewinds={len(log)} ", report)
            self.assertEqual([e["query"] for e in log], list(range(1, len(log) + 1)))
            self.assertEqual((path / "A.table").read_bytes(), (path / "B.table").read_bytes())

    def test_timeout_gives_inconclusive_report(self):
        with TemporaryDirectory() as folder, patch.object(Bench, "query", side_effect=TimeoutError):
            passed, report = rehearse(Path(folder))
            self.assertFalse(passed)
            self.assertIn("INCONCLUSIVE", report)
            self.assertFalse(list(Path(folder).glob("*.table")))
