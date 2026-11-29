"""Compare query schedules on the same QNX reference and frozen scoring corpus."""
from dataclasses import asdict
from itertools import count, product
import gzip
import json
import time

from . import export, oracle
from .abi import ALPHABET, Trace
from .learner import candidate_from_observations
from .understudy import Journal


def fixed_words(budget):
    """Breadth-first in ABI order. Truncate the last word to spend the exact remainder."""
    yield ()
    for length in count(1):
        for word in product(ALPHABET, repeat=length):
            if budget == 0:
                return
            word = word[:budget]
            budget -= len(word)
            yield word


class Observations:
    def __init__(self):
        self.traces = {}
        self.first_cost = {}
        self.required_cost = 0

    def add(self, word, trace, cost):
        for n in range(len(word) + 1):
            prefix = word[:n]
            value = Trace(trace.initial_pollin, trace.replies[:n])
            if self.traces.setdefault(prefix, value) != value:
                raise ValueError(f"fixed schedule observed inconsistent prefix {prefix}")
            self.first_cost.setdefault(prefix, cost)

    def query(self, word, *, deadline):
        # Cost when this prefix was first available at a completed query boundary.
        self.required_cost = max(self.required_cost, self.first_cost[word])
        return self.traces[word]


def compare(probe, active, path):
    budget = active.operations
    observed = Observations()
    ops = queries = 0
    deadline = time.monotonic() + 120
    with gzip.open(path.with_suffix(".fixed.jsonl.gz"), "wt") as stream:
        journal = Journal(probe, stream)
        for word in fixed_words(budget):
            trace = journal.query(word, deadline=deadline)
            queries += 1
            ops += len(word)
            observed.add(word, trace, ops)
    if ops != budget:
        raise ValueError("unequal symbol operation budgets")
    # Use the learner's own closure and consistency rules with only the fixed data available.
    fixed = candidate_from_observations(observed)
    if fixed and any(fixed.predict(w) != t for w, t in observed.traces.items()):
        fixed = None
    if fixed:
        export.save(fixed, path.with_suffix(".fixed.table"))

    cases = oracle.suite()
    with gzip.open(path.with_suffix(".score.jsonl.gz"), "wt") as stream:
        samples = oracle.measure(Journal(probe, stream), cases)
    candidates = [
        ("active", export.load(path), active.evidence, active.queries, active.candidate_ops[-1]),
        ("fixed", fixed, observed.traces, queries, observed.required_cost if fixed else None),
    ]
    result = {}
    for name, machine, evidence, rewinds, discovery in candidates:
        predict = machine.predict if machine else lambda word: None
        scored = oracle.score(samples, predict, evidence)
        result[name] = dict(symbol_operations=ops, queries=rewinds,
                            candidate_available_at=discovery,
                            total=asdict(scored.total), unseen=asdict(scored.unseen))
        candidate = f"first final candidate={discovery}" if machine else "no complete candidate"
        print(f"Budget {path.stem} {name:6s} {ops} ops  {candidate}"
              f"  exact={scored.total.exact}/{len(cases)}  abstained={scored.total.abstained}", flush=True)
    path.with_suffix(".comparison.json").write_text(json.dumps(result, indent=2) + "\n")
    if result["active"]["total"]["exact"] != len(cases):
        raise ValueError("learned table failed the guest scoring corpus")
