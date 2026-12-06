import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from host import check, export
from host.abi import Trace
from host.learner import Limits
from host.sim import Bench
from host.understudy import main

TABLE = Path(__file__).resolve().parents[1] / "evidence/phase4/A.table"
PIN = "b929f2305aaf3f769511ddcb5581228c12b6bef5e5537b135f04fb6390258125"


class CheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name) / "witness.json"
        self.machine = export.load(TABLE, PIN)

    def cli(self, cmd="check", candidate="sim:A", table=TABLE, pin=PIN):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = main([cmd, "--approved", str(table), "--pin", pin, "--candidate", candidate,
                           "--witness", str(self.out)])
        return status, output.getvalue()

    def test_release_and_replay_on_changed_and_fixed_revisions(self):
        self.assertEqual(self.cli()[0], 0)
        self.assertFalse(self.out.exists())
        status, output = self.cli(candidate="sim:B")
        self.assertEqual(status, 1)
        self.assertIn("BLUE", output)
        self.assertIn("GOLD", output)
        data = json.loads(self.out.read_text())
        self.assertEqual(data["word"], ["ARM", "EDGE_BLUE", "EDGE_GOLD", "READ"])
        self.assertEqual(self.cli("replay", "sim:B")[0], 1)
        self.assertEqual(self.cli("replay", "sim:A")[0], 0)
        data["expected"] = "changed expectation"
        self.out.write_text(json.dumps(data))
        self.assertEqual(self.cli("replay")[0], 2)

    def test_approval_is_independent_of_trailer(self):
        path = self.out.with_suffix(".table")
        path.write_bytes(TABLE.read_bytes().replace(b"424c5545", b"474f4c44"))
        status, message = self.cli(table=path)
        self.assertEqual(status, 2)
        self.assertIn("hash", message)
        status, message = self.cli(table=TABLE.with_name("B.table"))
        self.assertEqual(status, 2)
        self.assertIn("pinned hash", message)

    def test_budget_transport_timeout_and_nondeterminism(self):
        with self.assertRaisesRegex(ValueError, "cap"):
            check.check(self.machine, Bench(), limits=Limits(queries=1))
        for error in (TimeoutError("timeout"), OSError("unreachable")):
            with patch.object(Bench, "query", side_effect=error):
                self.assertEqual(self.cli()[0], 2)
        original = Bench.query
        def inconsistent(probe, word, **kwargs):
            trace = original(probe, word, **kwargs)
            return Trace(bool(word), trace.replies)
        with patch.object(Bench, "query", inconsistent):
            self.assertEqual(self.cli()[0], 2)
        self.assertFalse(self.out.exists())

    def test_empty_minimum_is_confirmed(self):
        original = Bench.query
        def ready_on_rewind(probe, word, **kwargs):
            return Trace(True, original(probe, word, **kwargs).replies)
        with patch.object(Bench, "query", ready_on_rewind):
            self.assertEqual(self.cli()[0], 1)
        self.assertEqual(json.loads(self.out.read_text())["word"], [])

    def test_registered_notification_has_its_own_oracle(self):
        muted = "registered=1 POLLIN=1 signal-pending=0"
        healthy = "registered=1 POLLIN=1 signal-pending=1"
        witness = check.check(self.machine, Bench(), lambda _: muted)
        self.assertEqual((witness.kind, witness.word), ("notification", check.WAKE_WORD))
        self.assertEqual(check.replay(witness, self.machine, Bench(), lambda _: muted), witness)
        self.assertIsNone(check.replay(witness, self.machine, Bench(), lambda _: healthy))
        readings = iter([muted, healthy])
        with self.assertRaisesRegex(ValueError, "nondeterministic"):
            check.check(self.machine, Bench(), lambda _: next(readings))
        with self.assertRaisesRegex(ValueError, "live guest"):
            check.replay(witness, self.machine, Bench(), None)

    def test_unconfirmed_prefix_is_inconclusive(self):
        original = Bench.query
        witness = ("ARM", "EDGE_BLUE", "EDGE_GOLD", "READ")
        def changes_on_rerun(probe, word, **kwargs):
            if word == witness:
                return original(Bench("A"), word, **kwargs)
            return original(probe, word, **kwargs)
        with patch.object(Bench, "query", changes_on_rerun):
            self.assertEqual(self.cli(candidate="sim:B")[0], 2)
        self.assertFalse(self.out.exists())
