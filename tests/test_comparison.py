from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from host import export
from host.comparison import compare, fixed_words
from host.learner import learn
from host.sim import Bench


class ScheduleComparisonTests(unittest.TestCase):
    def test_fixed_schedule_spends_partial_final_word(self):
        self.assertEqual(sum(map(len, fixed_words(8))), 8)
        self.assertEqual(list(fixed_words(0)), [()])

    def test_both_schedules_fit_from_their_own_observations(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "B.table"
            run = learn(Bench("B"))
            export.save(run.machine, path)
            compare(Bench("B"), run, path)
            results = json.loads(path.with_suffix(".comparison.json").read_text())
            for row in results.values():
                self.assertEqual(row["symbol_operations"], run.operations)
                self.assertEqual(row["total"]["exact"], 262)
                self.assertLessEqual(row["candidate_available_at"], run.operations)
            self.assertEqual(export.load(path), export.load(path.with_suffix(".fixed.table")))
