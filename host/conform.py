"""Compare two learned byte-stream tables and return the shortest disagreement.

Both tables are PTY1 files fitted by host.pty from fresh queries of a QNX
service. The comparison walks the reachable product of the two machines
breadth-first, so the first disagreement is a shortest witness for the learned
models. Operations outside either table's bounds are skipped, never guessed.

Exit 0: no reachable disagreement. Exit 1: disagreement, witness printed.
Exit 2: unreadable table.
"""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

from host.pty import OPS

NAMES = {"A": "write A", "B": "write B", "R": "read", "F": "tcflush", "O": "reopen"}


def load(path):
    lines = Path(path).read_text().splitlines()
    head = lines[0].split()
    if len(head) != 2 or head[0] != "PTY1":
        raise ValueError(f"{path}: not a PTY1 table")
    rows = {}
    for line in lines[1:]:
        parts = line.split()
        state, op = int(parts[0]), parts[1]
        if op not in OPS or (state, op) in rows:
            raise ValueError(f"{path}: bad row {line!r}")
        rows[state, op] = None if parts[2] == "-" else (int(parts[2]), parts[3])
    if len(rows) != int(head[1]) * len(OPS):
        raise ValueError(f"{path}: incomplete table")
    return rows


def project(reply, mode):
    """'full' compares return, errno, byte and readiness; 'bytes' only bytes read."""
    return reply if mode == "full" else reply.split(",")[2]


def diff(left, right, mode="full"):
    """Return (word, left_replies, right_replies) or None when equivalent."""
    seen = {(0, 0): ""}
    queue = deque([(0, 0)])
    while queue:
        pair = queue.popleft()
        word = seen[pair]
        for op in OPS:
            a, b = left[pair[0], op], right[pair[1], op]
            if a is None or b is None:
                continue
            if project(a[1], mode) != project(b[1], mode):
                return word + op, replay(left, word + op), replay(right, word + op)
            nxt = (a[0], b[0])
            if nxt not in seen:
                seen[nxt] = word + op
                queue.append(nxt)
    return None


def replay(table, word):
    state, out = 0, []
    for op in word:
        state, reply = table[state, op]
        out.append(reply)
    return out


def describe(reply):
    rc, err, byte, ready = reply.split(",")
    text = f"rc={rc}" + (f" {err}" if err != "-" else "")
    if byte != "-":
        text += f" byte={byte}"
    return text + f" POLLIN={ready}"


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("approved")
    parser.add_argument("candidate")
    parser.add_argument("--names", default="approved,candidate")
    parser.add_argument("--witness", type=Path, help="write JSON witness here on exit 1")
    args = parser.parse_args()
    names = args.names.split(",")
    try:
        left, right = load(args.approved), load(args.candidate)
    except (OSError, ValueError, IndexError) as exc:
        print(f"INCONCLUSIVE  {exc}")
        return 2
    found = diff(left, right)
    if found is None:
        print(f"MATCH     {names[1]} = {names[0]}: no reachable disagreement in the learned bounds")
        return 0
    data = diff(left, right, "bytes")
    record = {"approved": args.approved, "candidate": args.candidate, "names": names,
              "shortest": found[0], "shortest_bytes": data and data[0],
              "expected": found[1], "actual": found[2],
              "expected_bytes": data and data[1], "actual_bytes": data and data[2]}
    print(f"DIFFER    {names[1]} vs {names[0]}, shortest witness: {' > '.join(NAMES[o] for o in found[0])}")
    print(f"          {names[0]:>9}: {describe(found[1][-1])}")
    print(f"          {names[1]:>9}: {describe(found[2][-1])}")
    if data:
        print(f"          shortest witness that changes the bytes read: "
              f"{' > '.join(NAMES[o] for o in data[0])}")
        for name, replies in zip(names, data[1:]):
            print(f"          {name:>9}: " + " | ".join(describe(r) for r in replies))
    if args.witness:
        args.witness.write_text(json.dumps(record, indent=1) + "\n")
    return 1


if __name__ == "__main__":
    sys.exit(main())
