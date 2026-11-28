import sys
import time
import unittest

from host.abi import ALPHABET
from host.sim import Bench
from host.ssh_probe import SSHProbe


FAKE = """
from host.sim import Bench
import sys
bench = Bench('B')
for line in sys.stdin:
    op = line.rstrip('\\n')
    if op == 'REWIND':
        print('INITIAL', int(bench.rewind()), flush=True)
    else:
        r = bench.step(op)
        print(r.result, r.errno or '-', r.data.hex() or '-', int(r.pollin), flush=True)
"""


def local(code):
    return SSHProbe(command=[sys.executable, "-u", "-c", code])


class TransportTests(unittest.TestCase):
    def test_one_process_across_rewinds(self):
        with local(FAKE) as probe:
            for word in [(), ("ARM", "EDGE_BLUE"), ("READ",),
                         ("ARM", "ARM", "EDGE_BLUE", "EDGE_GOLD", "READ", "READ"),
                         ALPHABET * 9]:
                self.assertEqual(probe.query(word, deadline=time.monotonic() + 5),
                                 Bench("B").query(word))

    def test_bad_reply_discards_session(self):
        for response in ["INITIAL 2", "INITIAL 0\\n4 - 474f4c44 0", "INITIAL 0\\n0 - - 0 extra"]:
            code = f"input(); print('{response}', flush=True); input()"
            with self.subTest(response=response), local(code) as probe:
                with self.assertRaises(ValueError):
                    probe.query(("ARM",), deadline=time.monotonic() + 5)
                with self.assertRaisesRegex(ValueError, "closed"):
                    probe.query((), deadline=time.monotonic() + 5)

    def test_partial_line_eof(self):
        with local("input(); print('INITIAL 0', end='')") as probe:
            with self.assertRaisesRegex(ValueError, "missing probe reply"):
                probe.query((), deadline=time.monotonic() + 5)

    def test_stalled_peer_honors_deadline(self):
        with local("import time; input(); time.sleep(30)") as probe:
            with self.assertRaises(TimeoutError):
                probe.query((), deadline=time.monotonic() + 0.2)
            with self.assertRaisesRegex(ValueError, "closed"):
                probe.query((), deadline=time.monotonic() + 5)

    def test_remote_exit_status(self):
        with self.assertRaisesRegex(ValueError, "status 7"):
            with local("import sys; sys.stdin.read(); sys.exit(7)"):
                pass
