# Native poll reliability

| Campaign | Build under test | Before poll | After blocked registration | Total |
|---|---|---:|---:|---:|
| Initial | `0fe8bad` | 200/200 | 200/200 | 400/400 |
| Scored build | `7c52f13` | 200/200 | 200/200 | 400/400 |

Each cell uses one manager for 50 serial trials. The full cross product contains reference A, reference B, learned A and learned B with both edge orderings. The before-poll client opens fresh descriptors, cancels a pending sample, reacquires, verifies native POLLIN, consumes the expected four bytes, and checks EAGAIN and cleared readiness. In the after-registration case, each trial starts a fresh waiter. The supervisor matches its PID to the manager's positive registration and to its sleeping thread in `pidin`, then sends EDGE_BLUE from another process. The waiter must return POLLIN. The sender must see readiness, and the drain must return BLUE followed by EAGAIN. B also gets BLUE on this single-edge test.

Both campaigns had zero observed mismatches and zero missed wakes. Their 400 after-registration trials all include the pre-edge `SIGWAITINFO` row. The deliberately muted waiter in each full exhibit times out as expected and is outside these totals. [Initial per-cell counts](matrix/summary.md) · [Scored-build per-cell counts](release-matrix/summary.md)

The [first exhibit](first-exhibit.log) and [cold repeat](cold-exhibit.log) ran the same complete Gate 1 sequence around an observed QEMU stop and new boot. Their client hashes and table payload pins agree. The second matrix used the deployment in the scored [clean-clone manifest](../judge/manifest.json). The results describe these finite trials on one emulated machine.

The first two campaigns merged SSH stdout and stderr on the host. In the initial B/reference/after log, trial 21's two drain lines arrived just below the next trial header. The guest checked both replies before writing `pass 21`. Each cell has all 50 drain pairs. Future matrix runs merge the streams on the guest before SSH transports them. [Original lines](matrix/B-reference-after.log)
