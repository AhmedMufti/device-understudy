"""Release decision against an externally pinned DUTABLE 1 payload."""
from collections import deque
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from itertools import product
import json
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import time

from . import export, oracle
from .abi import ALPHABET, Trace, Word
from .learner import Limits, learn
from .sim import Bench
from .ssh_probe import SSHProbe

WAKE_WORD = ("ARM", "EDGE_BLUE")
SSH = Path(__file__).resolve().parents[1] / "scripts" / "guest_ssh.sh"


@dataclass(frozen=True)
class Failure:
    kind: str
    word: Word
    expected: str
    actual: str


def discrepancy(machine, word, trace):
    diff = oracle.first_difference(word, machine.predict(word), trace)
    if diff:
        return Failure("trace", diff.prefix, diff.expected, diff.actual)
    return None


def model_difference(approved, candidate):
    """Breadth-first product search. Visit each pair of states once."""
    queue = deque([(0, 0, ())])
    seen = {(0, 0)}
    if approved.pollin[0] != candidate.pollin[0]:
        return ()
    while queue:
        a, b, word = queue.popleft()
        for op, left, right in zip(ALPHABET, approved.rows[a], candidate.rows[b]):
            child = word + (op,)
            if left.reply != right.reply:
                return child
            pair = (left.target, right.target)
            if pair not in seen:
                seen.add(pair)
                queue.append((*pair, child))
    return None


@contextmanager
def endpoint(name, program):
    if name in ("sim:A", "sim:B"):
        yield Bench(name[-1]), None
        return
    if not name.startswith("/dev/") or not Path(name).name:
        raise ValueError("candidate must be sim:A, sim:B or a guest /dev/ path")
    def command(*options):
        return ["bash", str(SSH), shlex.join([program, *options, name])]

    def notification(deadline):
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise TimeoutError("notification deadline")
        result = subprocess.run(command("--notify"), stdout=subprocess.PIPE, check=True,
                                timeout=min(10, seconds), text=True)
        line = result.stdout.strip()
        if not re.fullmatch(r"registered=1 POLLIN=[01] signal-pending=[01]", line):
            raise ValueError(f"invalid notification observation {line!r}")
        return line
    with SSHProbe(command=command()) as probe:
        yield probe, notification


def wake_expected(machine):
    prediction = machine.predict(WAKE_WORD)
    arm, edge = prediction.replies
    if prediction.initial_pollin or arm.result != 0 or arm.pollin or edge.result != 0:
        raise ValueError("approved table outside the native registration profile")
    bit = int(edge.pollin)
    return f"registered=1 POLLIN={bit} signal-pending={bit}"


def wake_failure(machine, notification, deadline):
    expected = wake_expected(machine)
    actual = notification(deadline)
    if actual != expected:
        return Failure("notification", WAKE_WORD, expected, actual)
    return None


def check(machine, probe, notification=None, limits=Limits()):
    deadline = time.monotonic() + limits.seconds
    run = learn(probe, limits)
    print(f"Candidate learning: {run.queries} fresh queries, {run.operations} operations")
    if run.machine is None:
        raise ValueError(run.reason)
    evidence = run.evidence

    def fresh(word):
        trace = probe.query(word, deadline=deadline)
        if time.monotonic() >= deadline:
            raise TimeoutError("check deadline")
        for i in range(len(word) + 1):
            prefix = word[:i]
            observed = Trace(trace.initial_pollin, trace.replies[:i])
            if evidence.setdefault(prefix, observed) != observed:
                raise ValueError(f"nondeterminism at {prefix!r}")
        return discrepancy(machine, word, trace)

    found = []
    for word in run.queried:
        difference = discrepancy(machine, word, evidence[word])
        if difference:
            found.append(difference)
    predicted = model_difference(machine, run.machine)
    if predicted is not None:
        diff = fresh(predicted)
        if diff is None:
            raise ValueError("candidate model difference did not reproduce")
        found.append(diff)
    for case in oracle.suite():
        diff = fresh(case.word)
        if diff:
            found.append(diff)
    print(f"Scored {len(oracle.suite())} fresh words against approved table")
    # A shorter trace failure also explains why the wake precondition may fail.
    if notification and not any(len(f.word) < len(WAKE_WORD) for f in found):
        observed = wake_failure(machine, notification, deadline)
        repeated = wake_failure(machine, notification, deadline)
        if repeated != observed:
            raise ValueError("nondeterministic notification")
        actual = observed.actual if observed else wake_expected(machine)
        ordinary_bit = int(evidence[WAKE_WORD].replies[-1].pollin)
        if f"POLLIN={ordinary_bit} " not in actual:
            raise ValueError("readiness disagrees across native and ordinary edge trials")
        print("Native registered edge: " + (observed.actual if observed else "matched twice"))
        if observed:
            found.append(observed)
    if not found:
        return None
    best = min(found, key=lambda f: len(f.word))
    # A finite fitted model can hide state. Establish minimal length on the
    # endpoint itself, including power-on, before publishing a witness.
    extra = 0
    for n in range(len(best.word)):
        for word in product(ALPHABET, repeat=n):
            if word in evidence:
                diff = discrepancy(machine, word, evidence[word])
            else:
                if extra >= limits.queries:
                    raise ValueError("shortest-prefix query budget exhausted")
                diff = fresh(word)
                extra += 1
            if diff:
                best = diff
                break
        else:
            continue
        break
    if best.kind == "trace" and fresh(best.word) != best:
        raise ValueError("shortest prefix did not reproduce")
    return best


def document(failure, pin):
    return {"version": 1, "approved_sha256": pin, **asdict(failure), "word": list(failure.word)}


def read_witness(path, pin):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != 1 or data.get("approved_sha256") != pin:
        raise ValueError("invalid witness version or approved pin")
    word = data.get("word")
    kind = data.get("kind")
    if (not isinstance(word, list) or len(word) > 32 or any(s not in ALPHABET for s in word)
            or kind not in ("trace", "notification") or (kind == "notification" and tuple(word) != WAKE_WORD)
            or any(not isinstance(data.get(k), str) for k in ("expected", "actual"))
            or data["expected"] == data["actual"]):
        raise ValueError("invalid witness contract")
    return Failure(kind, tuple(word), data["expected"], data["actual"])


def replay(record, machine, probe, notification):
    deadline = time.monotonic() + 30
    if record.kind == "notification":
        if notification is None:
            raise ValueError("native notification witness needs a live guest")
        def trial():
            return wake_failure(machine, notification, deadline)
    else:
        def trial():
            return discrepancy(machine, record.word, probe.query(record.word, deadline=deadline))
    # Validate the recorded expectation even if a fixed endpoint now matches.
    if record.kind == "trace":
        trace = machine.predict(record.word)
        expected = (trace.replies[-1].describe(record.word[-1]) if record.word
                    else f"POLLIN={int(trace.initial_pollin)}")
    else:
        expected = wake_expected(machine)
    if record.expected != expected:
        raise ValueError("witness expectation differs from approved table")
    first = trial()
    if trial() != first:
        raise ValueError("nondeterministic replay")
    if first and first != record:
        raise ValueError(f"observed a different failure during replay: {first}")
    return first


def add_commands(commands):
    for name in ("check", "replay"):
        p = commands.add_parser(name, help=f"{name} against a pinned bench contract")
        p.add_argument("--approved", required=True, type=Path)
        p.add_argument("--pin", required=True, help="trusted SHA-256 of approved table payload")
        p.add_argument("--candidate", required=True, help="sim:A, sim:B or guest /dev/ path")
        p.add_argument("--probe", default="./probe", help="deployed QNX probe executable")
        p.add_argument("--witness", type=Path, required=name == "replay",
                       help="witness JSON (check creates a new file)")


def run_command(args):
    try:
        machine = export.load(args.approved, args.pin)
        print(f"Approved {args.approved} SHA256={args.pin}\nCandidate {args.candidate}", flush=True)
        with endpoint(args.candidate, args.probe) as (probe, notification):
            if args.command == "check":
                result = check(machine, probe, notification)
            else:
                result = replay(read_witness(args.witness, args.pin), machine, probe, notification)
        if result is None:
            print("MATCH (bounded check)" if args.command == "check" else "MATCH on witness")
            return 0
        if args.command == "check":
            handle = (args.witness.open("x", encoding="utf-8") if args.witness else
                      tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=".",
                                                  prefix="witness-", suffix=".json", delete=False))
            with handle:
                json.dump(document(result, args.pin), handle, indent=2)
                handle.write("\n")
            print(f"Witness {handle.name}")
        print(f"CONFIRMED {result.kind}: {' '.join(result.word) or '(power-on)'}"
              f"\n  expected {result.expected}\n  actual   {result.actual}")
        return 1
    except (ValueError, OSError, TimeoutError, subprocess.SubprocessError) as exc:
        print(f"INCONCLUSIVE: {exc}")
        return 2
