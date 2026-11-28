"""Frozen scoring corpus and whole-transcript comparison, independent of training."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from itertools import product
import random
import time

from .abi import ALPHABET, Probe, Trace, Word


BLIND_SEED = 314159


@dataclass(frozen=True)
class Case:
    group: str
    name: str
    word: Word


def directed(name: str, sequence: str) -> Case:
    return Case("directed", name, tuple(sequence.split()))


REACQUIRE = directed("reset and reacquire",
                     "ARM EDGE_BLUE RESET EDGE_GOLD READ ARM EDGE_BLUE EDGE_GOLD READ READ")
DIRECTED = (
    REACQUIRE,
    directed("reverse order", "ARM EDGE_GOLD EDGE_BLUE READ READ"),
    directed("busy while armed and pending", "ARM ARM EDGE_BLUE ARM READ ARM"),
    directed("cancel before edge", "ARM RESET EDGE_BLUE READ ARM EDGE_GOLD READ"),
    directed("discard pending sample", "ARM EDGE_GOLD RESET READ ARM EDGE_BLUE READ"),
    directed("idle and duplicate reads", "EDGE_GOLD READ ARM EDGE_GOLD READ READ EDGE_BLUE READ"),
)


def suite() -> tuple[Case, ...]:
    cases = [Case("exhaustive", " ".join(w) or "(empty)", w)
             for n in range(4) for w in product(ALPHABET, repeat=n)]
    rng = random.Random(BLIND_SEED)
    for i in range(100):
        word = tuple(rng.choice(ALPHABET) for _ in range(rng.randint(8, 24)))
        cases.append(Case("blind", f"blind-{i + 1}", word))
    return (*cases, *DIRECTED)


def measure(probe: Probe, cases: Iterable[Case]) -> dict[Case, Trace]:
    """Collect one fresh reference transcript per case for all comparisons."""
    return {case: probe.query(case.word, deadline=time.monotonic() + 120) for case in cases}


@dataclass(frozen=True)
class Difference:
    prefix: Word
    expected: str
    actual: str


def first_difference(word: Word, expected: Trace, actual: Trace) -> Difference | None:
    if len(expected.replies) != len(word):
        raise ValueError("incomplete reference transcript")
    if expected.initial_pollin != actual.initial_pollin:
        return Difference((), f"POLLIN={int(expected.initial_pollin)}",
                          f"POLLIN={int(actual.initial_pollin)}")
    for i, (symbol, reply) in enumerate(zip(word, expected.replies)):
        if i == len(actual.replies):
            return Difference(word[:i + 1], reply.describe(symbol), "missing reply")
        if reply != actual.replies[i]:
            return Difference(word[:i + 1], reply.describe(symbol), actual.replies[i].describe(symbol))
    if len(actual.replies) > len(word):
        return Difference(word, "end of trace", "extra reply")
    return None


@dataclass
class Counts:
    exact: int = 0
    wrong: int = 0
    abstained: int = 0

    @property
    def total(self):
        return self.exact + self.wrong + self.abstained

    def add(self, answered: bool, difference: Difference | None):
        if not answered:
            self.abstained += 1
        elif difference is None:
            self.exact += 1
        else:
            self.wrong += 1


@dataclass
class Score:
    total: Counts = field(default_factory=Counts)
    unseen: Counts = field(default_factory=Counts)
    groups: dict[str, Counts] = field(default_factory=dict)
    differences: dict[Case, Difference] = field(default_factory=dict)


def score(samples: Mapping[Case, Trace], predict: Callable[[Word], Trace | None],
          evidence: Mapping[Word, Trace]) -> Score:
    """Use evidence.get as the exact transcript-replay predictor. None abstains."""
    result = Score()
    for case, expected in samples.items():
        actual = predict(case.word)
        difference = None if actual is None else first_difference(case.word, expected, actual)
        if difference is not None:
            result.differences[case] = difference
        group = result.groups.setdefault(case.group, Counts())
        for counts in (result.total, group):
            counts.add(actual is not None, difference)
        if case.word not in evidence:
            result.unseen.add(actual is not None, difference)
    return result
