"""Fit a partial raw-input table using fresh stock PTY membership queries."""
import argparse
from collections import deque
from pathlib import Path
import subprocess

OPS = "ABRFO"
# Frozen before fitting. Each contains a distinguishing suffix beyond training.
HOLDOUT = ("AOBRROR", "AOFBROR", "BOARROR", "BOFAROR", "ABORARBRR",
           "BBOROFRAR", "AAROBRR", "RFFOBARRR")


def fit(query):
    traces = {}

    def observe(word):
        if word not in traces:
            trace = query(word)
            if len(trace) != len(word) + 1 or trace[0] != "0":
                raise ValueError(f"invalid trace for {word!r}: {trace}")
            for i in range(len(word) + 1):
                if traces.setdefault(word[:i], trace[:i+1]) != trace[:i+1]:
                    raise ValueError(f"unstable stock prefix {word[:i]!r}")
        return traces[word]

    def signature(word):
        trace = observe(word + "RR")
        return (trace[-3][-1], *trace[-2:])

    signatures = {signature(""): 0}
    pending = deque([""])
    rows = []
    while pending:
        word = pending.popleft()
        sig = signature(word)
        state = signatures[sig]
        for op in OPS:
            # Two successful drain observations make another write out of scope.
            if op in "AB" and all(reply.startswith("1,") for reply in sig[1:]):
                rows.append(f"{state} {op} -")
                continue
            child = word + op
            dest = signature(child)
            if dest not in signatures:
                if len(signatures) >= 16:
                    raise ValueError("stock state cap")
                signatures[dest] = len(signatures)
                pending.append(child)
            rows.append(f"{state} {op} {signatures[dest]} {observe(child)[-1]}")
    return [f"PTY1 {len(signatures)}", *rows], traces


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    out = args.directory
    with subprocess.Popen(args.command, text=True, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as proc, (out / "stock-queries.tsv").open("w") as log:
        asked = [0]

        def query(word):
            asked[0] += 1
            print(word, file=proc.stdin, flush=True)
            line = proc.stdout.readline().strip()
            if not line:
                raise ValueError(f"missing stock reply to {word!r}")
            print(word, line, sep="\t", file=log, flush=True)
            return tuple(line.split())

        try:
            table, traces = fit(query)
            trained = asked[0]
            (out / "raw.table").write_text("\n".join(table) + "\n")
            with (out / "stock-heldout.tsv").open("w") as stream:
                for word in HOLDOUT:
                    if word in traces:
                        raise ValueError(f"scoring word seen in training: {word}")
                    first = query(word)
                    if first != query(word):
                        raise ValueError(f"unstable held-out reply: {word}")
                    print(word, " ".join(first), sep="\t", file=stream)
        finally:
            proc.stdin.close()
        if proc.wait() != 0:
            raise ValueError("stock worker failed")
    print(f"Learned   {table[0].split()[1]} states from {trained} fresh queries; "
          f"{len(HOLDOUT)} held-out workflows kept unseen")


if __name__ == "__main__":
    main()
