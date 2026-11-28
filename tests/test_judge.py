import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from host.sim import Bench
from host.understudy import rehearse


class JudgeTests(unittest.TestCase):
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
