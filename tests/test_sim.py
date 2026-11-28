import unittest

from host.abi import Reply
from host.sim import Bench


class BenchTests(unittest.TestCase):
    def test_capture_and_consume(self):
        trace = Bench().query(tuple("EDGE_GOLD READ ARM ARM EDGE_BLUE ARM EDGE_GOLD READ READ".split()))
        empty = Reply(-1, "EAGAIN", b"", False)
        self.assertFalse(trace.initial_pollin)
        self.assertEqual(trace.replies, (
            Reply(0, None, b"", False), empty, Reply(0, None, b"", False),
            Reply("EBUSY", None, b"", False), Reply(0, None, b"", True),
            Reply("EBUSY", None, b"", True), Reply(0, None, b"", True),
            Reply(4, None, b"BLUE", False), empty,
        ))

    def test_reset_armed_or_pending(self):
        for preparation in [("ARM",), ("ARM", "EDGE_GOLD")]:
            trace = Bench().query(preparation + ("RESET", "EDGE_BLUE", "READ", "ARM"))
            self.assertEqual(trace.replies[-4:], (
                Reply(0, None, b"", False), Reply(0, None, b"", False),
                Reply(-1, "EAGAIN", b"", False), Reply(0, None, b"", False),
            ))

    def test_unusual_lengths_preserve_sample(self):
        bench = Bench()
        bench.query(("ARM", "EDGE_BLUE"))
        self.assertEqual(bench.read(0), Reply(0, None, b"", True))
        for size in (-1, 1, 3, 5, 8):
            self.assertEqual(bench.read(size), Reply(-1, "EINVAL", b"", True))
        self.assertEqual(bench.read().data, b"BLUE")

    def test_lab_rewind_is_independent(self):
        bench = Bench()
        bench.query(("ARM", "EDGE_GOLD"))
        self.assertFalse(bench.rewind())
        self.assertEqual(bench.read().errno, "EAGAIN")
        self.assertEqual(bench.step("ARM").result, 0)
        with self.assertRaises(ValueError):
            bench.step("EDGE")
