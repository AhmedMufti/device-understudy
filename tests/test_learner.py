from itertools import product
import unittest
from unittest.mock import patch

from host.abi import ALPHABET, Reply, Trace
from host.learner import Limits, learn
from host.sim import Bench


class DelayedBusy:
    """Only a multistep continuation can distinguish early access prefixes."""

    def query(self, word, *, deadline):
        replies = []
        for i, symbol in enumerate(word):
            if symbol == "READ":
                reply = Reply(-1, "EAGAIN", b"", False)
            else:
                result = "EBUSY" if i >= 3 and symbol == "ARM" else 0
                reply = Reply(result, None, b"", False)
            replies.append(reply)
        return Trace(False, tuple(replies))


class LearnerTests(unittest.TestCase):
    def test_closure_and_accounting(self):
        device = Bench()
        run = learn(device)
        self.assertEqual(run.status, "learned", run.reason)
        self.assertEqual(len(run.machine.rows), 4)
        self.assertLessEqual(run.queries, 1000)
        self.assertEqual(run.queries, len(run.queried))
        self.assertGreater(run.queries, len(set(run.queried)))
        self.assertEqual(run.operations, sum(map(len, run.queried)))
        self.assertLessEqual(max(map(len, run.queried)), 32)
        for split in run.splits:
            self.assertNotEqual(split.left_reply, split.right_reply)
        for word in product(ALPHABET, repeat=4):
            self.assertEqual(run.machine.predict(word), device.query(word))

    def test_counterexample_adds_prefixes_and_consistency_adds_suffix(self):
        device = DelayedBusy()
        run = learn(device)
        self.assertEqual(run.status, "learned", run.reason)
        self.assertTrue(run.counterexamples)
        self.assertTrue(any(s.decision == "consistency" and len(s.suffix) > 1
                            for s in run.splits))
        self.assertEqual(len(run.machine.rows), 4)
        for word in product(("RESET", "ARM"), repeat=6):
            self.assertEqual(run.machine.predict(word), device.query(word, deadline=0))

    def test_current_readiness_separates_otherwise_identical_rows(self):
        class Ready:
            def query(self, word, *, deadline):
                replies = tuple(Reply(-1, "EAGAIN", b"", False) if a == "READ"
                                else Reply(0, None, b"", a == "ARM") for a in word)
                return Trace(True, replies)

        run = learn(Ready())
        self.assertEqual(run.status, "learned", run.reason)
        self.assertEqual(run.machine.pollin, (True, False))

    def test_caps_return_no_partial_machine(self):
        for limits, reason in [(Limits(states=3), "state cap"), (Limits(length=2), "length cap"),
                               (Limits(queries=8), "query cap"), (Limits(seconds=0), "time cap")]:
            with self.subTest(limits=limits):
                run = learn(Bench(), limits)
                self.assertEqual(run.status, "inconclusive")
                self.assertIn(reason, run.reason)
                self.assertIsNone(run.machine)
                self.assertLessEqual(run.queries, limits.queries)
                self.assertLessEqual(max(map(len, run.queried), default=0), limits.length)

    def test_deadline_checked_on_return_from_probe(self):
        now = [0]

        class Slow:
            def query(self, word, *, deadline):
                self.deadline = deadline
                now[0] = deadline + 1
                return Trace(False, ())

        probe = Slow()
        with patch("host.learner.time.monotonic", side_effect=lambda: now[0]):
            run = learn(probe)
        self.assertEqual(probe.deadline, 120)
        self.assertEqual(run.reason, "time cap")
        self.assertEqual(run.queries, 1)

    def test_contradictory_repeat_invalidates_run(self):
        class Unstable(Bench):
            def __init__(self):
                super().__init__()
                self.seen = set()

            def query(self, word, *, deadline):
                trace = super().query(word, deadline=deadline)
                repeat = word in self.seen
                self.seen.add(word)
                return Trace(repeat, trace.replies)

        run = learn(Unstable())
        self.assertEqual(run.status, "inconclusive")
        self.assertIn("unstable", run.reason)
        self.assertIsNone(run.machine)

    def test_short_probe_reply_is_inconclusive(self):
        class Broken:
            def query(self, word, *, deadline):
                return Trace(False, ())

        self.assertIn("malformed", learn(Broken()).reason)
