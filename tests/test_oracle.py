import unittest

from host.abi import Reply, Trace
from host.oracle import Case, Counts, DIRECTED, first_difference, measure, score, suite
from host.sim import Bench


class OracleTests(unittest.TestCase):
    def test_frozen_suite(self):
        cases = suite()
        self.assertEqual(cases, suite())
        self.assertEqual(len(set(c.word for c in cases)), len(cases))
        for n in range(4):
            self.assertEqual(sum(len(c.word) == n for c in cases), 5 ** n)
        blind = [c for c in cases if c.group == "blind"]
        self.assertEqual(len(blind), 100)
        self.assertTrue(all(8 <= len(c.word) <= 24 for c in blind))
        self.assertTrue(all(len(c.word) > 3 for c in DIRECTED))

    def test_replay_and_unseen_denominators(self):
        words = [(), ("ARM",), ("READ",)]
        samples = measure(Bench(), [Case("test", str(i), w) for i, w in enumerate(words)])
        evidence = {w: Bench().query(w) for w in words[:2]}
        result = score(samples, evidence.get, evidence)
        self.assertEqual(result.total, Counts(exact=2, abstained=1))
        self.assertEqual(result.unseen, Counts(abstained=1))
        self.assertEqual(result.total, result.groups["test"])
        self.assertEqual(result.differences, {})

    def test_first_divergence_in_middle_includes_actual_and_expected(self):
        class StaleReset(Bench):
            def step(self, symbol):
                if symbol == "RESET" and self.pollin:
                    return Reply(0, None, b"", True)
                return super().step(symbol)

        samples = measure(Bench(), DIRECTED)
        result = score(samples, StaleReset().query, {})
        diff = result.differences[DIRECTED[0]]
        self.assertGreater(result.total.wrong, 0)
        self.assertEqual(diff.prefix, ("ARM", "EDGE_BLUE", "RESET"))
        self.assertIn("POLLIN=0", diff.expected)
        self.assertIn("POLLIN=1", diff.actual)

    def test_empty_and_partial_traces(self):
        empty = Trace(False, ())
        self.assertEqual(first_difference((), empty, Trace(True, ())).prefix, ())
        one = Bench().query(("READ",))
        self.assertEqual(first_difference(("READ",), one, empty).actual, "missing reply")
        self.assertEqual(first_difference((), empty, one).actual, "extra reply")
        with self.assertRaises(ValueError):
            first_difference(("READ",), empty, empty)
