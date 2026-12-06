from pathlib import Path
import unittest

from host.pty import HOLDOUT, fit

CAPTURE = Path(__file__).resolve().parents[1] / "evidence/real_target"


class StockFitTests(unittest.TestCase):
    def test_rebuild_from_archived_stock_replies(self):
        samples = {}
        for line in (CAPTURE / "stock-queries.tsv").read_text().splitlines():
            word, replies = line.split("\t")
            trace = tuple(replies.split())
            self.assertEqual(samples.setdefault(word, trace), trace)
        requested = set()

        def query(word):
            requested.add(word)
            return samples[word]

        lines, prefixes = fit(query)
        self.assertEqual(lines, (CAPTURE / "raw.table").read_text().splitlines())
        self.assertTrue(set(HOLDOUT).isdisjoint(prefixes))
        self.assertTrue(set(HOLDOUT).isdisjoint(requested))
        self.assertEqual((CAPTURE / "stock-heldout.tsv").read_bytes(),
                         (CAPTURE / "table-heldout.tsv").read_bytes())

    def test_contradictory_stock_prefix_stops_fit(self):
        def query(word):
            if word == "RR":
                return ("0", "-1,EAGAIN,-,0", "-1,EAGAIN,-,0")
            return ("1",) * (len(word) + 1)
        with self.assertRaises(ValueError):
            fit(query)
