"""Run the offline judge rehearsal with python -m host.understudy judge."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import mkdtemp

from . import export, oracle
from .abi import Probe, Trace, Word
from .learner import CHALLENGES, TRAIN_SEED, Run, learn
from .sim import Bench


EXPERIMENT_FREEZE = "31245c0"


class Journal:
    """Write replies as received, including uncached repeats and power-on readiness."""

    def __init__(self, probe: Probe, stream):
        self.probe = probe
        self.stream = stream
        self.sequence = 0

    def query(self, word: Word, *, deadline: float) -> Trace:
        self.sequence += 1
        trace = self.probe.query(word, deadline=deadline)
        row = dict(version=1, query=self.sequence, word=word, initial_pollin=trace.initial_pollin,
                   replies=[dict(result=r.result, errno=r.errno, hex=r.data.hex(), pollin=r.pollin)
                            for r in trace.replies])
        self.stream.write(json.dumps(row, separators=(",", ":")) + "\n")
        return trace


def words(word: Word) -> str:
    return " ".join(word) or "(power-on)"


def training_summary(revision: str, run: Run) -> list[str]:
    lines = [f"Revision {revision}  {run.status}  queries/rewinds={run.queries}  "
             f"symbol operations={run.operations}  elapsed={run.elapsed:.3f}s"]
    if run.machine is None:
        return lines + [f"Reason  {run.reason}"]
    lines.append(f"States={len(run.machine.rows)}  counterexamples={len(run.counterexamples)}")
    for split in run.splits:
        def observed(answer):
            if isinstance(answer, bool):
                return f"POLLIN={int(answer)}"
            return ", ".join(r.describe(a) for a, r in zip(split.suffix, answer))
        suffix = words(split.suffix) if split.suffix else "(readiness snapshot)"
        lines.extend([f"  {split.decision} with suffix {suffix}",
                      f"    after {words(split.left)} -> {observed(split.left_reply)}",
                      f"    after {words(split.right)} -> {observed(split.right_reply)}"])
    return lines


def score_summary(title: str, result: oracle.Score) -> list[str]:
    lines = [title, "  cases         total  exact  wrong  abstained"]
    for group, counts in [("all", result.total), ("unseen", result.unseen), *result.groups.items()]:
        lines.append(f"  {group:<12} {counts.total:>5}  {counts.exact:>5}  "
                     f"{counts.wrong:>5}  {counts.abstained:>9}")
    if result.differences:
        case, first = next(iter(result.differences.items()))
        lines += [f"  First mismatch in {case.name} at {words(first.prefix)}",
                  f"    reference {first.expected}", f"    candidate {first.actual}"]
    return lines


def rehearse(directory: Path) -> tuple[bool, str]:
    training = []
    models = {}
    runs = {}
    for rev in ("A", "B"):
        with (directory / f"{rev}.queries.jsonl").open("w", encoding="ascii") as stream:
            run = learn(Journal(Bench(rev), stream))
        training.extend(training_summary(rev, run))
        if run.machine is None:
            return False, "\n".join(["INCONCLUSIVE", *training])
        path = directory / f"{rev}.table"
        digest = export.save(run.machine, path)
        models[rev] = export.load(path, digest)
        training.append(f"Table SHA-256  {digest}\n")
        runs[rev] = run

    # Both tables are now pinned. Score fresh references with the same corpus.
    cases = oracle.suite()
    scoring = []
    passed = True
    exhibit = []
    for rev in ("A", "B"):
        samples = oracle.measure(Bench(rev), cases)
        evidence = runs[rev].evidence
        matched = oracle.score(samples, models[rev].predict, evidence)
        replay = oracle.score(samples, evidence.get, evidence)
        passed &= matched.total.exact == len(cases)
        scoring.extend(score_summary(f"{rev} table against {rev}", matched))
        scoring.extend(score_summary(f"{rev} transcript replay against {rev}", replay))
        if rev == "B":
            previous = oracle.score(samples, models["A"].predict, runs["A"].evidence)
            scoring.extend(score_summary("A table against B", previous))
            case = oracle.REACQUIRE
            failure = previous.differences.get(case)
            withheld = all(case.word not in session.evidence for session in runs.values())
            passed &= withheld
            exhibit = [f"Workflow  {words(case.word)}", f"Withheld from both runs  {withheld}"]
            if failure:
                i = len(failure.prefix) - 1
                exhibit += [f"First divergent prefix  {words(failure.prefix)}",
                            f"  B reference  {failure.expected}",
                            f"  A table      {failure.actual}"]
                if i >= 0:
                    reply = models["B"].predict(case.word).replies[i]
                    exhibit.append(f"  B table      {reply.describe(case.word[i])}")
                passed &= (i >= 0 and case.word[i] == "READ"
                           and samples[case].replies[i].data == b"GOLD"
                           and models["A"].predict(case.word).replies[i].data == b"BLUE")
            else:
                exhibit.append("A table matched the B workflow unexpectedly.")
                passed = False
            exhibit.append(f"B table matched complete workflow  {case not in matched.differences}")
    lines = ["Device Understudy | Blind simulated firmware change",
             "Host rehearsal with team-authored fixtures and post-call POLLIN snapshots.",
             f"Learner, table and scoring freeze  {EXPERIMENT_FREEZE}", "", *exhibit, "",
             f"Learning seed {TRAIN_SEED}  challenge words {CHALLENGES}  scoring seed {oracle.BLIND_SEED}",
             *training, *scoring, "", f"Verdict  {'PASS' if passed else 'FAIL'}"]
    return passed, "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    judge = commands.add_parser("judge", help="learn and score both simulated revisions offline")
    judge.add_argument("--guest", action="store_true", help="run the live QNX judge in Linux/WSL")
    judge.add_argument("--output", type=Path, default=Path("evidence"),
                       help="parent directory for fresh runs (default: evidence)")
    from . import check
    check.add_commands(commands)
    args = parser.parse_args(argv)
    if args.command != "judge":
        return check.run_command(args)
    if args.guest:
        script = Path(__file__).resolve().parents[1] / "scripts" / "judge.sh"
        return subprocess.call(["bash", str(script), str(args.output.resolve())])
    args.output.mkdir(parents=True, exist_ok=True)
    directory = Path(mkdtemp(prefix="judge-", dir=args.output))
    passed, report = rehearse(directory)
    path = directory / "report.txt"
    path.write_text(report + "\n", encoding="utf-8")
    print(report)
    print(f"\nReport  {path}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
