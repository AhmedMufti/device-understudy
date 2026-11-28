import hashlib
from pathlib import Path
import tempfile
import unittest

from host.export import dumps, load, loads, save
from host.learner import learn
from host.sim import Bench


class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.machine = learn(Bench()).machine
        cls.blob = dumps(cls.machine)

    def test_canonical_and_pinned(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.table"
            digest = save(self.machine, path)
            machine = load(path, digest)
            self.assertEqual(machine, self.machine)
            self.assertEqual(dumps(machine), self.blob)
            with self.assertRaisesRegex(ValueError, "pinned"):
                load(path, "0" * 64)

    def test_damaged_files(self):
        for blob in [b"", self.blob[:-1], self.blob + b"x", b"X" + self.blob[1:],
                     self.blob * 100]:
            with self.subTest(size=len(blob)), self.assertRaises(ValueError):
                loads(blob)

    def test_rehashed_malformed_tables(self):
        lines = self.blob.splitlines()[:-1]
        def changed(index, value):
            return lines[:index] + [value] + lines[index + 1:]

        cases = [
            changed(0, b"DUTABLE 2"), changed(1, b"ALPHABET READ"),
            changed(2, b"STATES 9 INITIAL 0 POLLIN 000000000"),
            changed(2, b"STATES 4 INITIAL 1 POLLIN 0011"),
            changed(2, b"STATES 4 INITIAL 0 POLLIN 001"),
            lines[:-1], lines + [lines[-1]], changed(4, lines[3]),
            changed(3, b"9 ARM 0 0 - - 0"), changed(3, b"0 ARM 8 0 - - 0"),
            changed(3, b"0 ARM 0 0 - - 1"), changed(3, b"0 ARM 0 0 - - 2"),
            changed(3, b"0 ARM 0 0 EBUSY - 0"), changed(3, b"0 ARM 0 0 - 424c5545 0"),
            changed(4, b"0 RESET 0 EBUSY - - 0"), changed(7, b"0 READ 0 4 - - 0"),
            changed(7, b"0 READ 0 -1 EAGAIN 474f4c44 0"), changed(7, b"0 READ 0 4 - cafe 0"),
            changed(7, b"0 READ 0 4 - 00000000 0"), changed(7, b"0 READ 0 -1 - - 0"),
            changed(0, b"\xff"), changed(3, b"0 ARM 0 0  - - 0"),
        ]
        for altered in cases:
            payload = b"\n".join(altered) + b"\n"
            digest = hashlib.sha256(payload).hexdigest().encode()
            with self.subTest(altered=altered[:8]), self.assertRaises(ValueError):
                loads(payload + b"SHA256 " + digest + b"\n")
