"""Driver mutation testing from a learned machine.

Every plausible single-edge bug of the learned driver becomes a mutant: an
operation that has no effect, an operation that loses the queue, a read that
returns the wrong byte or a spurious EAGAIN, a flush that is refused. Mutants
that behave exactly like the original are discarded, as are duplicates. A test
suite (a list of operation words with the driver's expected replies) kills a
mutant when some word observes a different reply. The tool scores a given suite
and generates one that kills every remaining mutant, with a shortest witness per
mutant. Selected mutant tables can be served by guest/pty_table.c on QNX.

Exit 0: the given suite kills every mutant. Exit 1: survivors remain.
"""
import argparse
from collections import deque
import json
from pathlib import Path
import sys

from host.conform import NAMES, load
from host.diagram import names
from host.pty import HOLDOUT, OPS


def readiness(table):
    ready = {0: "0"}
    for (_, _), cell in sorted(table.items()):
        if cell:
            ready.setdefault(cell[0], cell[1].split(",")[3])
    return ready


def run(table, word):
    """Replies along word, or None at the first operation outside the table."""
    state, out = 0, []
    for op in word:
        cell = table.get((state, op))
        if cell is None:
            out.append(None)
            return out
        state, reply = cell
        out.append(reply)
    return out


def distinguishing(table, p, q):
    """Shortest word whose replies differ when started from states p and q."""
    seen = {(p, q): ""}
    queue = deque([(p, q)])
    while queue:
        a, b = queue.popleft()
        word = seen[a, b]
        for op in OPS:
            x, y = table[a, op], table[b, op]
            if (x is None) != (y is None) or (x and x[1] != y[1]):
                return word + op
            if x is None:
                continue
            nxt = (x[0], y[0])
            if nxt not in seen:
                seen[nxt] = word + op
                queue.append(nxt)
    return None


def first_difference(a, b):
    seen = {(0, 0): ""}
    queue = deque([(0, 0)])
    while queue:
        p, q = queue.popleft()
        word = seen[p, q]
        for op in OPS:
            x, y = a[p, op], b[q, op]
            if x is None and y is None:
                continue
            if (x is None) != (y is None) or x[1] != y[1]:
                return word + op
            nxt = (x[0], y[0])
            if nxt not in seen:
                seen[nxt] = word + op
                queue.append(nxt)
    return None


def mutants(table):
    label, ready = names(table), readiness(table)
    out = []

    def add(kind, s, op, cell, text):
        m = dict(table)
        m[s, op] = cell
        out.append({"kind": kind, "state": s, "op": op, "text": text, "table": m})

    for (s, op), cell in sorted(table.items()):
        if cell is None:
            continue
        d, reply = cell
        rc, err, byte, _ = reply.split(",")
        where = f"in state {label[s]}"
        if d != s:
            r = f"{rc},{err},{byte},{ready[s]}"
            add("no-effect", s, op, (s, r), f"{NAMES[op]} {where} leaves the queue unchanged")
        if d != 0 and op != "R":
            add("loses-queue", s, op, (0, f"{rc},{err},{byte},0"), f"{NAMES[op]} {where} empties the queue")
        if op == "R" and byte in "AB":
            other = "B" if byte == "A" else "A"
            add("wrong-byte", s, op, (d, f"{rc},{err},{other},{ready[d]}"), f"read {where} returns {other} instead of {byte}")
            add("spurious-eagain", s, op, (s, f"-1,EAGAIN,-,{ready[s]}"), f"read {where} fails with EAGAIN while data is queued")
        if op == "F" and rc == "0":
            add("flush-refused", s, op, (s, f"-1,ENOTTY,-,{ready[s]}"), f"tcflush {where} fails with ENOTTY and keeps the queue")
    kept = []
    for m in out:
        w = first_difference(table, m["table"])
        if w is None:
            continue  # equivalent to the real driver
        if any(first_difference(m["table"], k["table"]) is None for k in kept):
            continue  # duplicate behavior
        m["witness"] = w
        kept.append(m)
    return kept


def killed(table, mutant, suite):
    for word in suite:
        if run(table, word) != run(mutant, word):
            return word
    return None


def generate(table, muts):
    """Characterization suite (access word + op + distinguishing suffix), then a
    greedy cover of the mutants with the shortest words that still kill them."""
    access = {0: ""}
    queue = deque([0])
    while queue:
        s = queue.popleft()
        for op in OPS:
            c = table[s, op]
            if c and c[0] not in access:
                access[c[0]] = access[s] + op
                queue.append(c[0])
    states = sorted(access)
    suffixes = {""}
    for i, p in enumerate(states):
        for q in states[i + 1:]:
            w = distinguishing(table, p, q)
            if w:
                suffixes.add(w)
    full = set()
    for s in states:
        for op in OPS:
            if table[s, op] is None:
                continue
            for w in suffixes:
                word = access[s] + op + w
                if None not in run(table, word):
                    full.add(word)
    full = sorted(full, key=lambda w: (len(w), w))
    remaining = list(muts)
    chosen = []
    while remaining:
        best = max(full, key=lambda w: (sum(killed(table, m["table"], [w]) is not None for m in remaining), -len(w)))
        hits = [m for m in remaining if killed(table, m["table"], [best])]
        if not hits:
            break
        chosen.append(best)
        remaining = [m for m in remaining if m not in hits]
    return full, chosen


def save(table, path):
    n = max(s for s, _ in table) + 1
    rows = [f"PTY1 {n}"]
    for s in range(n):
        for op in OPS:
            c = table[s, op]
            rows.append(f"{s} {op} -" if c is None else f"{s} {op} {c[0]} {c[1]}")
    Path(path).write_text("\n".join(rows) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("table", type=Path)
    ap.add_argument("--suite", help="comma-separated words (default: the 8 held-out integration workflows)")
    ap.add_argument("--out", type=Path, help="write report.json and survivor mutant tables here")
    ap.add_argument("--name", default="driver")
    args = ap.parse_args()
    table = load(args.table)
    suite = args.suite.split(",") if args.suite else list(HOLDOUT)
    muts = mutants(table)
    survivors = [m for m in muts if killed(table, m["table"], suite) is None]
    full, chosen = generate(table, muts)
    gen_survivors = [m for m in muts if killed(table, m["table"], chosen) is None]
    kinds = {}
    for m in muts:
        kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    print(f"Mutants   {len(muts)} distinct single-edge bugs of the learned {args.name}")
    print(f"          {', '.join(f'{v} {k}' for k, v in sorted(kinds.items(), key=lambda kv: -kv[1]))}")
    print(f"Suite     {len(suite)} integration workflows kill {len(muts) - len(survivors)}/{len(muts)}")
    shown = sorted(survivors, key=lambda m: m["kind"] != "flush-refused")[:3]
    for m in shown:
        print(f"  survives  {m['text']}  (witness {m['witness']})")
    if len(survivors) > len(shown):
        print(f"  ... and {len(survivors) - len(shown)} more survivors, listed in report.json")
    print(f"Generated {len(chosen)} workflows (from {len(full)} characterization words) "
          f"kill {len(muts) - len(gen_survivors)}/{len(muts)}")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        for i, m in enumerate(survivors):
            save(m["table"], args.out / f"survivor-{i}.table")
        report = {"driver": args.name, "mutants": len(muts), "kinds": kinds,
                  "suite": suite, "suite_kills": len(muts) - len(survivors),
                  "survivors": [{"text": m["text"], "kind": m["kind"], "witness": m["witness"],
                                 "table": f"survivor-{i}.table",
                                 "suite_replies": {w: run(m["table"], w) for w in suite},
                                 "witness_original": run(table, m["witness"]),
                                 "witness_mutant": run(m["table"], m["witness"])}
                                for i, m in enumerate(survivors)],
                  "generated": chosen, "generated_kills": len(muts) - len(gen_survivors),
                  "all": [{"text": m["text"], "kind": m["kind"], "witness": m["witness"]} for m in muts]}
        (args.out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    return 0 if not survivors else 1


if __name__ == "__main__":
    sys.exit(main())
