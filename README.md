# Device Understudy

Learn the observable behavior of a shared acquisition instrument, then test its client while the bench is offline.

## Run the host rehearsal

From this directory, use Python 3.10 or newer. Both commands run offline with the standard library.

```sh
python -m host.understudy judge
python -m unittest discover -s tests -v
```

The judge cold-learns two team-authored simulated instruments. Its held-out workflow discards a pending sample, sends a late edge, rearms, sends BLUE and GOLD, then reads twice. On the first read after reacquisition, the old table returns four bytes of BLUE. Revision B returns GOLD. The newly learned table returns GOLD and agrees with B through the final empty read.

Each invocation writes a fresh run directory under `evidence/` and prints the path to `report.txt`. Use `judge --output DIR` to choose its parent. The report includes the failing prefix, both table hashes, observed splits, training costs and scores. The directory also contains the reloadable tables and a JSONL journal of every completed training query for each revision. A passing rehearsal exits with status 0. A failed comparison or inconclusive learning run exits with status 1.

## Acquisition contract

| Input | Observable behavior |
| --- | --- |
| ARM | Arms an idle bench. Returns the devctl code EBUSY when already armed or holding a sample. |
| RESET | Discards a pending sample and cancels the acquisition. |
| EDGE_BLUE, EDGE_GOLD | Delivers a literal four-byte token. Idle edges are ignored. In one acquisition A keeps the first token and B keeps the latest. |
| READ | A nonblocking four-byte read consumes the pending token. An empty read returns -1 with errno EAGAIN. |

Every reply includes the post-call POLLIN snapshot. Raw traces preserve the devctl return code and the read byte count or -1 with a separate errno. The simulator also accepts zero-length reads and returns zero. Other unsupported sizes fail with EINVAL and preserve the pending sample. These sizes are outside the five-symbol learning alphabet.

## How the learner builds a table

1. A membership query starts with a lab-only power-on rewind, records initial readiness, and executes a word of input symbols. The learner knows the alphabet and observes the replies. It caches observed prefixes within one run and periodically repeats a physical query to check determinism. Each fresh call counts as one query and one rewind. The operation count sums the submitted word lengths, including repeats.
2. An observation-table row describes the state after an access prefix. Its first entry is the current readiness. Each remaining entry holds the entire reply sequence for a distinguishing suffix. The initial suffixes are the five individual symbols. For example, histories ending in a pending BLUE or GOLD sample are both readable. Appending READ distinguishes them by their bytes.
3. For closure, the learner promotes an extended prefix when its row has no representative. For consistency, it checks that equal rows have equal successor rows under each input. When successors differ, it prepends the input to their distinguishing suffix and fills the new column. Each distinct row in a closed, consistent table becomes one state.
4. The learner checks the candidate against its accumulated observations and 100 seeded random challenge words. A mismatch adds the divergent prefix and all its prefixes to the table, then closure and consistency run again. This is a bounded equivalence check. The per-revision limits are eight states, 1,000 fresh queries, 32 symbols per query, and 120 seconds. A cap, timeout or contradictory reply yields an inconclusive result. A future SSH probe can implement `host.abi.Probe.query` and use its monotonic deadline for transport timeouts.
5. Before scoring, the judge saves each model and reloads it against the pinned SHA-256. The compact ASCII file declares its version, alphabet order, state count, initial state and per-state readiness bits. There is one ordered cell per state and symbol. The loader checks bounded size, hash, cell identity, destination, status, errno, payload and agreement between each incoming POLLIN and destination readiness.

## Reading the scores

The learner, interpreter, exporter, scoring cases and seeds were frozen at `31245c0` before the B fixture was added in `c5e0f50`. The learner uses seed 271828. The scoring harness uses 314159. Each revision receives 156 exhaustive words of length 0–3, 100 blind words of length 8–24, and six directed workflows. A word scores exact only if initial readiness and every complete reply match.

Exact transcript replay uses the same training evidence, including observed prefixes of longer queries. It abstains on a missing continuation. The unseen row counts scoring words absent even as prefixes of training queries. These scores measure generalization on the published corpus. The host observes simulated readiness. Native QNX notification delivery and a sleeping client require a guest run.

| Location | Purpose |
| --- | --- |
| host/ | Python standard-library device ABI, active learner, table interpreter, oracle and CLI |
| guest/ | QNX 8 C sources for two resource managers, acquisition client and bench tools |
| scripts/ | Reproduction and target spike helpers |
| tests/ | Windows-compatible unit and experiment tests |
| docs/ | Protocol, target checks and evidence interpretation |

Original work under the MIT license. The reference instruments are simulated. The host tools run locally. QNX build and runtime verification require an authorized SDK and guest.
