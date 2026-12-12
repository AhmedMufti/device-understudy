import json
from pathlib import Path
import subprocess
import sys
import unittest

from host.conform import diff, load, replay

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / "evidence/conform"
APPROVED = ROOT / "evidence/real_target/raw.table"


class ConformTests(unittest.TestCase):
    def test_stock_pty_matches_its_approved_pin(self):
        self.assertIsNone(diff(load(APPROVED), load(CAPTURE / "pty.table")))

    def test_fifo_stand_in_shortest_witnesses(self):
        pty, fifo = load(CAPTURE / "pty.table"), load(CAPTURE / "fifo/raw.table")
        word, expected, actual = diff(pty, fifo)
        self.assertEqual(word, "F")
        self.assertEqual((expected[-1], actual[-1]), ("0,-,-,0", "-1,ENOTTY,-,0"))
        word, expected, actual = diff(pty, fifo, "bytes")
        self.assertEqual(word, "AFR")
        self.assertEqual((expected[-1], actual[-1]), ("-1,EAGAIN,-,0", "1,-,A,0"))

    def test_witness_is_shortest(self):
        pty, fifo = load(CAPTURE / "pty.table"), load(CAPTURE / "fifo/raw.table")
        for a in "ABRO":
            for b in "ABRO":
                word = a + b
                try:
                    left, right = replay(pty, word), replay(fifo, word)
                except TypeError:
                    continue  # outside the learned bounds
                self.assertEqual([r.split(",")[2] for r in left],
                                 [r.split(",")[2] for r in right])

    def test_archived_live_replays_match_learned_predictions(self):
        witness = json.loads((CAPTURE / "witness.json").read_text())
        words = [witness["shortest"], witness["shortest_bytes"]] * 2
        for svc, table in (("pty", CAPTURE / "pty.table"), ("fifo", CAPTURE / "fifo/raw.table")):
            live = (CAPTURE / f"live-{svc}.txt").read_text().splitlines()
            for word, line in zip(words, live):
                self.assertEqual(line, " ".join(["0", *replay(load(table), word)]))

    def test_real_serial_driver_matches_pty_and_differs_from_fifo(self):
        pty, ser = load(CAPTURE / "pty.table"), load(CAPTURE / "ser/raw.table")
        self.assertIsNone(diff(pty, ser))
        word, expected, actual = diff(ser, load(CAPTURE / "fifo/raw.table"), "bytes")
        self.assertEqual(word, "AFR")
        self.assertEqual((expected[-1], actual[-1]), ("-1,EAGAIN,-,0", "1,-,A,0"))

    def test_learned_doubles_reproduce_each_stock_service(self):
        for stock, table in (("pty-stock-heldout.tsv", "pty-table-heldout.tsv"),
                             ("fifo/stock-heldout.tsv", "fifo/table-heldout.tsv"),
                             ("ser/stock-heldout.tsv", "ser/table-heldout.tsv")):
            lines = (CAPTURE / stock).read_text().splitlines()
            self.assertEqual(len(lines), 8)
            self.assertEqual(lines, (CAPTURE / table).read_text().splitlines())

    def test_cli_exit_codes(self):
        run = lambda *a: subprocess.run([sys.executable, "-m", "host.conform", *map(str, a)],
                                        cwd=ROOT, capture_output=True, text=True).returncode
        self.assertEqual(run(APPROVED, CAPTURE / "pty.table"), 0)
        self.assertEqual(run(CAPTURE / "pty.table", CAPTURE / "fifo/raw.table"), 1)
        self.assertEqual(run(CAPTURE / "pty.table", ROOT / "README.md"), 2)


if __name__ == "__main__":
    unittest.main()
