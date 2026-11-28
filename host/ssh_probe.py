"""Persistent, single-caller transport for the QNX probe. One rewind per word."""

import argparse
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from pathlib import Path
import shlex
import subprocess
import time

from . import export
from .abi import ALPHABET, Reply, Trace, Word, validate_reply
from .learner import learn
from .oracle import REACQUIRE
from .understudy import Journal, training_summary


class SSHProbe:
    def __init__(self, host="root@127.0.0.1", *, port=2222, program="./probe", command=None):
        """command can replace the complete ssh argv, e.g. for local tests."""
        if command is None:
            command = ["ssh", "-T", "-o", "BatchMode=yes", "-p", str(port),
                       "--", host, shlex.quote(program)]
        self._process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self._worker = ThreadPoolExecutor(max_workers=1)
        self._closed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close(abort=exc_type is not None)

    def close(self, *, abort=False):
        if self._closed:
            return
        self._closed = True
        process = self._process
        try:
            if abort:
                process.kill()
            else:
                # EOF lets the remote supervisor retire its own manager and report errors.
                try:
                    process.stdin.close()
                except BrokenPipeError:
                    pass
            try:
                code = process.wait(timeout=10)
            except subprocess.TimeoutExpired as exc:
                process.kill()
                process.wait()
                raise TimeoutError("probe did not exit after EOF") from exc
            if code and not abort:
                raise ValueError(f"probe exited with status {code}")
        finally:
            self._worker.shutdown(wait=True)
            process.stdout.close()
            try:
                process.stdin.close()
            except BrokenPipeError:
                pass

    def _line(self):
        data = self._process.stdout.readline(96)
        if not data.endswith(b"\n"):
            raise ValueError("truncated, oversized or missing probe reply")
        return data[:-1].removesuffix(b"\r").decode("ascii")

    def _exchange(self, word):
        # Batch short groups to avoid a network round trip for every symbol.
        # Limit outstanding lines so neither side fills the other side's pipe.
        commands = ("REWIND", *word)
        replies = []
        for start in range(0, len(commands), 32):
            batch = commands[start:start + 32]
            self._process.stdin.write(("\n".join(batch) + "\n").encode("ascii"))
            self._process.stdin.flush()
            for op in batch:
                line = self._line()
                if op == "REWIND":
                    if line not in ("INITIAL 0", "INITIAL 1"):
                        raise ValueError(f"invalid rewind reply {line!r}")
                    initial = line == "INITIAL 1"
                    continue
                fields = line.split(" ")
                if len(fields) != 4:
                    raise ValueError(f"invalid {op} reply {line!r}")
                result, error, payload, ready = fields
                if result not in ("0", "4", "-1", "EBUSY") or ready not in ("0", "1"):
                    raise ValueError(f"invalid {op} reply {line!r}")
                if payload not in ("-", "424c5545", "474f4c44"):
                    raise ValueError(f"invalid sample bytes {payload!r}")
                reply = Reply(result if result == "EBUSY" else int(result),
                              None if error == "-" else error,
                              b"" if payload == "-" else bytes.fromhex(payload), ready == "1")
                validate_reply(op, reply)
                replies.append(reply)
        return Trace(initial, tuple(replies))

    def query(self, word: Word, *, deadline: float) -> Trace:
        if self._closed:
            raise ValueError("probe session is closed")
        if any(symbol not in ALPHABET for symbol in word):
            raise ValueError("unknown input symbol")
        if time.monotonic() >= deadline:
            raise TimeoutError("probe deadline expired")
        future = self._worker.submit(self._exchange, word)
        try:
            remaining = None if deadline == float("inf") else max(0, deadline - time.monotonic())
            trace = future.result(timeout=remaining)
            if time.monotonic() >= deadline:
                raise TimeoutError("probe deadline expired")
            return trace
        except (FutureTimeout, TimeoutError) as exc:
            self.close(abort=True)
            raise TimeoutError("probe deadline expired") from exc
        except (ValueError, OSError) as exc:
            self.close(abort=True)
            raise ValueError(f"probe transport failed: {exc}") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description="Cold-learn a guest via a probe subprocess")
    parser.add_argument("--compare", action="store_true", help="compare query orders on this reference")
    parser.add_argument("table", type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER, help="complete ssh/probe command")
    args = parser.parse_args(argv)
    if not args.command:
        parser.error("supply a probe command after the table path")
    with SSHProbe(command=args.command) as probe:
        with args.table.with_suffix(".queries.jsonl").open("w", encoding="ascii") as stream:
            def progress(message):
                print(f"Trace {args.table.stem}  {message}", flush=True)
            run = learn(Journal(probe, stream), on_event=progress)
        print("\n".join(training_summary(args.table.stem, run)), flush=True)
        if run.machine is None:
            return 1
        if REACQUIRE.word in run.evidence:
            print("The exhibit workflow was observed during training.")
            return 1
        digest = export.save(run.machine, args.table)
        print(f"{args.table} SHA-256 {digest}", flush=True)
        if args.compare:
            from .comparison import compare
            compare(probe, run, args.table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
