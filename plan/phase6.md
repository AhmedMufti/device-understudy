# Phase 6 release decision and stock PTY, 7 December 2026

Both tasks ran on one QNX 8.0.0 x86-64 guest under WSL/QEMU TCG with 1 GiB guest RAM. The clean-checkout native judge passed in 130.6 seconds. The guest was stopped after the second-boot checks.

## Task A — release decision

`python3 -m host.understudy check` accepts a separately pinned approved DUTABLE and either a named guest device or an A/B simulator. It learns and scores the candidate without updating the approval. It compares reachable pairs of fitted states and 262 freshly measured scoring words. Before reporting drift it checks all shorter five-symbol words against candidate evidence, taking extra measurements as needed, and repeats the selected failure from independent rewind. A dedicated native registration trial exercises a difference invisible to the ordinary table. The replay command checks the pin again and repeats the recorded trial. [Commands, budgets and CI usage](../docs/CHECK.md) · [Disabled example](../docs/ci-example.yml)

| Approved / candidate | Exit | Measured decision |
|---|---:|---|
| A / A, B / B | 0 | Bounded match, including native registration. |
| A / B | 1 | ARM EDGE_BLUE EDGE_GOLD READ. Expected BLUE, got GOLD. |
| A / C | 1 | ARM EDGE_BLUE. Expected POLLIN=1, got 0. |
| A / muted A | 1 | ARM EDGE_BLUE with input notification armed before the edge. POLLIN=1, expected signal pending=1, got 0. |
| A / absent guest path | 2 | Probe could not open the device. |
| Changed table bytes, or B substituted with its own valid checksum | 2 | Invalid internal checksum, or mismatch against the independent A pin. Both verification tests used the host CLI. |

The three red witnesses reproduced immediately and after a cold boot. The original B witness returned 0 on A after that boot. The native notification check samples a blocked signal after a synchronous edge and readiness snapshot. Its delivery obligation is supplied by the bench profile. Ordinary transport timeouts are inconclusive. The simulator covers synchronous observations only. Green is bounded by the learned hypothesis and measured histories. [Guest runs and JSON witnesses](../evidence/check/) · [Original witnesses on the second boot](../evidence/check/cold-replay/)

## Task B — GO for bounded stock substitution

The [spike decision](phase6_spike.md) records the contract fixed before fitting and the successful gate before judge integration. Fresh stock pairs in raw mode supplied 28 training queries. Two successive reads separated seven observable states. The same client opened the same lab alias under the stock service and the table server, with the stock pair closed before substitution. All eight held-out histories matched in full. All eight were absent from training prefixes. The subsequent clean-checkout judge independently rebuilt the table and repeated the 8/8 score. Its read-back PTY client hash was `6e38e3f75e6f9c67689ce6ed37ceb4798a8b1eba184468ddb599464a251108a0` on both sides. [Stock contract](../docs/STOCK_PTY.md) · [Queries, table and native observations](../evidence/real_target/) · [Clean judge and manifest](../evidence/real_target/clean-judge/)

A separate 40-pair alternating run on stock returned the queued A on 20/20 fresh opens without flush and the new B on 20/20 with input flush. Each row records the actual returns, bytes and readiness. The learned service covers one raw input reader, two possible bytes, at most two outstanding bytes and fresh opens. The consumer, adapter, bounds and held-out workloads are team-authored. No hardware, independent application validation, full POSIX terminal emulation or scheduling latency claim. [40-trial transcript](../evidence/real_target/fresh-reader-40.tsv)

## Verification and commits

All 37 host tests passed on Ubuntu/WSL and Windows. Tests cover changed approvals with both broken and internally valid checksums, unstable probes, timeouts, budget exhaustion, shortest-prefix confirmation, replay on a repaired candidate and reconstructing the stock fit from captured observations. The clean native judge ran from `e9afc09`. The historical film predates this build. The original acquisition client source stayed the same, but the shared probe I/O library changed its rebuilt ELF hash. The judge manifest records that binary separately from the PTY consumer. [Host test log](../evidence/check/host-tests.log) · [Clean judge output](../evidence/real_target/clean-judge/judge.log)

| Commit | Change |
|---|---|
| `a81fafe` | Freeze the stock contract and acceptance gate. |
| `fcf332b` | Stock adapter, query fit, native table service, spike decision and evidence. |
| `270333f` | Integrate stock target into the guest judge. |
| `25a5f09` | Select a live device path and measure registered input delivery. |
| `6412f9a` | Release checker, replay and regression tests. |
| `e9afc09` | Reproducible fixture runner and initial live release decisions. |
| `cc4a872` | README, command guides, CI example and stock-fit tests. |
| `a66f7ce` | Cold-boot verification, tamper cases, host tests and 40 stock trials. |
