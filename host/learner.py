"""Bounded observation-table learning against a deterministic, resettable probe."""

from dataclasses import dataclass, field
import random
import time

from .abi import ALPHABET, Probe, Reply, Trace, Word, validate_reply
from .machine import Cell, Machine


TRAIN_SEED = 271828
CHALLENGES = 100


@dataclass(frozen=True)
class Limits:
    states: int = 8
    queries: int = 1000
    length: int = 32
    seconds: float = 120


@dataclass(frozen=True)
class Split:
    decision: str
    left: Word
    right: Word
    suffix: Word
    left_reply: tuple[Reply, ...] | bool
    right_reply: tuple[Reply, ...] | bool


@dataclass
class Run:
    status: str = "inconclusive"
    reason: str = ""
    machine: Machine | None = None
    queries: int = 0
    operations: int = 0
    elapsed: float = 0
    # Exact replay may use any observed prefix, including equivalence probes.
    evidence: dict[Word, Trace] = field(default_factory=dict)
    queried: list[Word] = field(default_factory=list)
    candidate_ops: list[int] = field(default_factory=list)
    splits: list[Split] = field(default_factory=list)
    counterexamples: list[Word] = field(default_factory=list)


class _Stop(Exception):
    """Run ended without a supported candidate."""


class _Table:
    def __init__(self, probe: Probe, limits: Limits, run: Run, deadline: float, on_event=None):
        self.on_event = on_event
        self.probe = probe
        self.limits = limits
        self.run = run
        self.deadline = deadline
        self.prefixes: list[Word] = [()]
        self.suffixes = [(a,) for a in ALPHABET]

    def check_time(self):
        if time.monotonic() >= self.deadline:
            raise _Stop("time cap")

    def fresh(self, word: Word) -> Trace:
        self.check_time()
        if len(word) > self.limits.length:
            raise _Stop("word length cap")
        if self.run.queries >= self.limits.queries:
            raise _Stop("fresh query cap")
        self.run.queried.append(word)
        self.run.queries += 1
        self.run.operations += len(word)
        trace = self.probe.query(word, deadline=self.deadline)
        self.check_time()
        if (not isinstance(trace, Trace) or type(trace.initial_pollin) is not bool
                or type(trace.replies) is not tuple or len(trace.replies) != len(word)):
            raise _Stop("malformed probe trace")
        for symbol, reply in zip(word, trace.replies):
            validate_reply(symbol, reply)
        for end in range(len(word) + 1):
            prefix = word[:end]
            observed = Trace(trace.initial_pollin, trace.replies[:end])
            previous = self.run.evidence.setdefault(prefix, observed)
            if previous != observed:
                raise _Stop(f"unstable probe at prefix {prefix!r}: {previous!r} vs {observed!r}")
        return trace

    def observe(self, word: Word) -> Trace:
        self.check_time()
        if word in self.run.evidence:
            return self.run.evidence[word]
        # Periodically exercise the same physical query again, bypassing the cache.
        if self.run.queries and self.run.queries % 25 == 0:
            self.fresh(self.run.queried[self.run.queries // 25])
        return self.fresh(word)

    def ready(self, prefix: Word) -> bool:
        trace = self.observe(prefix)
        return trace.replies[-1].pollin if prefix else trace.initial_pollin

    def outputs(self, prefix: Word, suffix: Word) -> tuple[Reply, ...]:
        return self.observe(prefix + suffix).replies[len(prefix):]

    def row(self, prefix: Word) -> tuple:
        return (self.ready(prefix), *(self.outputs(prefix, s) for s in self.suffixes))

    def distinction(self, left: Word, right: Word, rows: dict) -> Word:
        """Select the first experimental column on which the two rows disagree."""
        for suffix, a, b in zip([()] + self.suffixes, rows[left], rows[right]):
            if a != b:
                return suffix
        raise AssertionError("expected distinct rows")

    def record(self, decision: str, left: Word, right: Word, suffix: Word):
        def reply(prefix):
            return self.outputs(prefix, suffix) if suffix else self.ready(prefix)
        self.run.splits.append(Split(decision, left, right, suffix, reply(left), reply(right)))

    def candidate(self) -> Machine:
        while True:
            extensions = [p + (a,) for p in self.prefixes for a in ALPHABET]
            rows = {p: self.row(p) for p in dict.fromkeys(self.prefixes + extensions)}
            representatives = {}
            for p in self.prefixes:
                representatives.setdefault(rows[p], p)
            if len(representatives) > self.limits.states:
                raise _Stop("state cap")
            missing = next((p for p in extensions if rows[p] not in representatives), None)
            if missing is not None:
                if len(representatives) >= self.limits.states:
                    raise _Stop("state cap")
                # Prefer a witness with the same current readiness, if one exists.
                left = next((p for p in representatives.values()
                             if rows[p][0] == rows[missing][0]), ())
                self.record("closure", left, missing, self.distinction(left, missing, rows))
                if self.on_event:
                    suffix = " ".join(self.run.splits[-1].suffix) or "POLLIN snapshot"
                    self.on_event(f"q={self.run.queries} states={len(representatives)+1}"
                                  f"  after {' '.join(missing)}  suffix={suffix}")
                self.prefixes.append(missing)
                continue
            if self.refine_inconsistent(rows, representatives):
                continue
            ids = {row: i for i, row in enumerate(representatives)}
            transitions = []
            for p in representatives.values():
                transitions.append(tuple(
                    Cell(ids[rows[p + (a,)]], self.outputs(p, (a,))[0]) for a in ALPHABET
                ))
            return Machine(tuple(row[0] for row in representatives), tuple(transitions))

    def refine_inconsistent(self, rows, representatives) -> bool:
        for p in self.prefixes:
            other = representatives[rows[p]]
            if p == other:
                continue
            for a in ALPHABET:
                left, right = p + (a,), other + (a,)
                if rows[left] != rows[right]:
                    suffix = (a,) + self.distinction(left, right, rows)
                    self.record("consistency", p, other, suffix)
                    self.suffixes.append(suffix)
                    return True
        return False

    def challenge(self, machine: Machine) -> Word | None:
        def mismatch(word, trace):
            replies = machine.predict(word).replies
            for end, (a, b) in enumerate(zip(trace.replies, replies), 1):
                if a != b:
                    return word[:end]
            return None

        # Respect all prior evidence after each refinement, including old challenges.
        for word in self.run.queried:
            self.check_time()
            difference = mismatch(word, self.run.evidence[word])
            if difference:
                return difference
        rng = random.Random(TRAIN_SEED)
        for _ in range(CHALLENGES):
            size = rng.randint(1, min(32, self.limits.length))
            word = tuple(rng.choice(ALPHABET) for _ in range(size))
            difference = mismatch(word, self.observe(word))
            if difference:
                return difference
        return None


def candidate_from_observations(probe: Probe) -> Machine | None:
    """Fit the same initial closed table using a read-only prefix store."""
    try:
        return _Table(probe, Limits(), Run(), float("inf")).candidate()
    except (KeyError, _Stop):
        return None


def learn(probe: Probe, limits: Limits = Limits(), *, on_event=None) -> Run:
    """Cold-learn one session. A timeout, contradiction or cap yields no model."""
    start = time.monotonic()
    run = Run()
    table = _Table(probe, limits, run, start + limits.seconds, on_event)
    try:
        while True:
            machine = table.candidate()
            run.candidate_ops.append(run.operations)
            if on_event:
                on_event(f"q={run.queries} candidate={len(machine.rows)} states  checking challenges")
            difference = table.challenge(machine)
            table.check_time()
            if difference is None:
                run.machine = machine
                run.status = "learned"
                break
            run.counterexamples.append(difference)
            if on_event:
                on_event(f"q={run.queries} counterexample={' '.join(difference)}")
            for end in range(1, len(difference) + 1):
                if difference[:end] not in table.prefixes:
                    table.prefixes.append(difference[:end])
    except (_Stop, TimeoutError, ValueError) as exc:
        run.reason = str(exc) or type(exc).__name__
    run.elapsed = time.monotonic() - start
    return run
