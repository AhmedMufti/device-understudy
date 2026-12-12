# Device Understudy

[![release-gate](https://github.com/AhmedMufti/device-understudy/actions/workflows/ci.yml/badge.svg)](https://github.com/AhmedMufti/device-understudy/actions/workflows/ci.yml)

**Learned test doubles and a release gate for QNX devices.** Device Understudy calls a device's public interface on QNX 8.0 (open, read, write, devctl, poll) and learns what the device actually does as a small state machine. It then uses that machine in three ways:

- **Stand in for the device.** A native QNX resource manager serves the learned machine at the same path, so the unchanged client runs without the hardware.
- **Gate a release.** It diffs the device against an approved machine. A difference fails the release and saves the shortest witness that can be replayed.
- **Test your tests.** It turns the learned machine into every distinct single-edge driver bug and scores your test suite against them. It then generates a suite that catches all of them.

Category · **Developer Tooling & Host Tools** · [**Watch the 2:37 demo on YouTube**](https://youtu.be/zmwNf2UJxFo) · [MP4](demo/device-understudy.mp4) · [Ten judge questions](docs/FAQ.md) · [Hands-on codelab](docs/CODELAB.md)

## Which test double tells the truth? Three stock QNX services

Serial code is often tested against a pseudo-terminal or a pipe instead of the UART. We pointed one five-operation adapter at three services that ship with QNX 8.0. The operations are write A or B, read, `tcflush`, and reopen. The services are:

- the real serial driver `devc-ser8250`, on the guest's emulated 8250 UART, fed bytes from the host end of the line
- the pseudo-terminal manager `devc-pty`
- a FIFO from the `pipe` manager

Each one was learned from fresh queries as a seven-state machine. Then `python3 -m host.conform` searched each pair of learned machines breadth-first for the shortest disagreement.

| Learned on QNX 8.0 | Compared with the real serial driver | Learned double against its own service |
|---|---|---|
| `devc-ser8250` (UART) | (reference) | 8/8 held-out workflows exact |
| `devc-pty` | **MATCH**: no reachable disagreement, exit 0 | 8/8 exact, same client ELF |
| FIFO (`pipe`) | **DIFFER**, exit 1: `tcflush` fails with `ENOTTY`. Write A, flush, read returns the stale A. | 8/8 exact |

<p align="center"><img src="docs/img/pty.svg" width="49%" alt="Learned devc-pty machine: tcflush returns every state to empty"> <img src="docs/img/fifo.svg" width="49%" alt="Learned FIFO machine: tcflush fails with ENOTTY and keeps the queue"></p>

These diagrams are drawn from the learned tables, with states named by the bytes each machine delivers when drained. The [serial driver's machine](docs/img/ser.svg) is identical to the one on the left.

```text
$ python3 -m host.conform ser.table fifo.table --names serial,fifo
DIFFER    fifo vs serial, shortest witness: tcflush
             serial: rc=0 POLLIN=0
               fifo: rc=-1 ENOTTY POLLIN=0
          shortest witness that changes the bytes read: write A > tcflush > read
             serial: rc=1 POLLIN=1 | rc=0 POLLIN=0 | rc=-1 EAGAIN POLLIN=0
               fifo: rc=1 POLLIN=1 | rc=-1 ENOTTY POLLIN=1 | rc=1 byte=A POLLIN=0
```

Within this contract, a pty is a faithful stand-in for the serial driver. A FIFO is not: flushing stale input fails on it, and a client that ignores the return code reads the stale byte. The witnesses were replayed twice on the live services, and every learned prediction held.

The UART also caught a bug in our own harness. The client waited for POLLIN after each write. On a pty the byte is queued before `write` returns. On a UART, earlier input already makes the reader ready while the next byte is still on the line, so `ABRR` read A, then EAGAIN. The client now waits for `FIONREAD` to grow. A stand-in that never shows such timing cannot reveal this kind of race.

| Also measured on the QNX guest | Result |
|---|---|
| `devc-pty` learned again from scratch against its approved pin | MATCH, exit 0 |
| Stale-byte behavior on fresh stock pty pairs, no flush / flush first | stale A 20/20 / fresh B 20/20 |

[Conformance capture](evidence/conform/) · [Stock contract](docs/STOCK_PTY.md) · [Serial worker](guest/ser_pair.c) · [UART relay](host/ser_relay.py)

## Would your tests notice a driver bug?

`python3 -m host.mutate` derives every plausible single-edge bug from the learned serial driver. A bug might be an operation with no effect, one that empties the queue, a wrong byte, a spurious EAGAIN, or a refused flush. Bugs that behave exactly like the driver are discarded, and so are duplicates. That leaves **47 distinct mutants**. The 8 held-out integration workflows catch 36. The 11 that survive are mostly flush and reopen bugs that only show with two bytes queued. One is "tcflush fails with ENOTTY and keeps the queue", which is exactly how the FIFO stand-in behaves. A suite developed against a FIFO could not notice the driver regressing into one. A suite of **14 generated workflows** (access word, operation, distinguishing suffix) catches **47/47**.

| On the QNX 8.0 guest, served by the learned-table resource manager | Result |
|---|---|
| Surviving mutants, integration workflows | all 8 workflows pass against the buggy driver |
| Same mutants, generated witness (for example `write A > write A > tcflush`) | caught, exactly as the model predicted |
| All 11 survivors, generated 14-workflow suite | caught 11/11 |

[Mutation report](evidence/conform/mutate/report.json) · [Live runs](evidence/conform/mutate/) · [Mutation tool](host/mutate.py)

## Gate a release

`check` compares a candidate device, either live on the QNX guest or simulated, with an approved table whose hash is pinned separately. It exits **0** for a bounded match, **1** for a confirmed difference and **2** for inconclusive. On a difference it searches for the shortest failing prefix, confirms it from an independent rewind and saves a witness that `replay` re-executes.

| Approved A against | Exit | Shortest confirmed witness, live on QNX |
|---|---:|---|
| A | 0 | Bounded match, including native notification delivery |
| firmware B | 1 | `ARM EDGE_BLUE EDGE_GOLD READ`: expected BLUE, got GOLD |
| firmware C | 1 | `ARM EDGE_BLUE`: expected POLLIN=1, got 0 |
| A with its notify trigger muted | 1 | POLLIN=1, but the registered notification never arrives |
| an absent device, or a tampered approval | 2 | Inconclusive, with the reason |

All three red witnesses replayed again after a cold boot. The [CI workflow](.github/workflows/ci.yml) runs on every push. It runs the host tests, the simulator gate (green on A, red on B with a witness) and the conformance diffs over the tables learned on QNX. The live gate runs on a bench runner that holds the QNX SDK. [Commands](docs/CHECK.md) · [Bench workflow](docs/ci-example.yml) · [Guest captures](evidence/check/)

## The first experiment: a bench instrument whose firmware changed

The project started with a shared bench instrument. Send two samples, BLUE then GOLD. Firmware A keeps the first and firmware B keeps the latest. Here is what the unchanged QNX client printed on fresh opens of `/dev/understudy0`:

```text
old-table      sample=BLUE exit=0
new-reference  sample=GOLD exit=0
replacement    sample=GOLD exit=0
```

The last read came from the learned replacement after the reference had exited. These instruments are team-authored simulations running on QNX 8.0, which is why the stock-service results above matter.

## Run the exhibit

From a Linux or WSL Ubuntu checkout with the licensed SDP and image prepared, run the judge as the image owner. One command boots the guest, cross-compiles everything, and runs the bench instrument experiment all three stock services (`devc-pty`, the FIFO and the `devc-ser8250` serial driver), and mutation testing of the learned serial driver. [First-time SDK and image setup](docs/BUILD.md)

```bash
python3 -m host.understudy judge --guest
```

Look for `REGRESSION`, the replacement's `sample=GOLD exit=0`, `ref-mute ... waiter=TIMEOUT post-edge-POLLIN=1`, and the three stock-service sections ending in `Held-out ... 8/8 workflows exact` `Verdict   serial driver vs devc-pty: MATCH   vs FIFO: DIFFER`, and `Verdict   integration suite: 36/47 bugs caught   generated suite: 47/47 with 14 workflows`. The terminal prints a verdict and the path to a fresh manifest. Run `bash scripts/stop_guest.sh` when finished. For a standard-library-only rehearsal on any Python 3.10+ host, run `python -m host.understudy judge`. For the tests, run `python -m unittest discover -s tests -v`.

## What runs where

```text
Ubuntu / WSL host                       QNX 8.0 x86-64 guest (1 GiB, TCG)
qcc -- cross-build guest ELFs ---SSH--> ref_device, table_server, probe, pty_table, workers
learner --- words / replies -----SSH--> probe / pty_client -- open/read/write/devctl/poll --+
   |                                                                                      |
   |                                     stock: devc-ser8250 (/dev/ser2), devc-pty, pipe <+
   |   host end of COM2 --- bytes ---> devc-ser8250 receive line
   |
   +-- learned table --> table_server / pty_table (resmgr_attach) --> same path --> unchanged client
   +-- conform / check --> MATCH (exit 0) or DIFFER + shortest replayable witness (exit 1)
```

The learner starts each query with an independent power-on rewind. It observes devctl return codes, read counts, errno, payload bytes and post-call readiness. It groups access histories by their responses to suffixes, grows the table until it is closed and consistent, and runs 100 seeded challenge words. ARM distinguishes idle from armed. READ distinguishes two readable states holding different bytes. A counterexample refines the table. Contradictions and exhausted limits end learning as inconclusive. [Learner](host/learner.py) · [Example live trace](evidence/judge/B.training)

The client discards a pending capture with RESET, sends a late edge, rearms, sends two samples, polls and reads twice. A keeps the first coalesced sample. B keeps the latest. The B reference retires and its path disappears before the pinned B table attaches. Each client run opens fresh descriptors. A second control injects a RESET that acknowledges success while retaining a pending slot. The probe finds stale BLUE and the same client exits 1. [Client](guest/client.c) · [Captured reset replies](evidence/judge/reset-fault.stdout)

## Measured results

| QNX observation | Revision A | Revision B |
|---|---:|---:|
| Active training queries / symbol operations | 212 / 2,014 | 212 / 2,014 |
| States / challenge counterexamples | 4 / 0 | 4 / 0 |
| Active training time | 3.926 s | 3.378 s |
| Active / fixed candidate available at symbol operation | 334 / 830 | 334 / 830 |
| Whole transcripts exact, active and fixed | 262/262 each | 262/262 each |
| Edge before poll, reference / learned manager | 50/50 each | 50/50 each |
| Edge after blocked registration, reference / learned manager | 50/50 each | 50/50 each |

The fixed schedule submits words breadth-first in ABI order and truncates its last word to spend exactly 2,014 symbols. Both fits use the same observation-table closure and consistency rules. The fixed candidate cost is the completed-query boundary at which all observations needed to reconstruct it were available. Rewinds are counted separately (212 active, 552 fixed). The active total includes repeat queries and challenge words. Both tables were frozen before scoring against fresh QNX reference replies on 156 short exhaustive, 100 seeded long and six directed workflows. Of these, 149 active and 106 fixed cases per revision were unseen even as training prefixes. The earlier candidate is a result for this fixture and order. [A comparison](evidence/judge/A.comparison.json) · [B comparison](evidence/judge/B.comparison.json)

The unchanged client had SHA-256 `9b0ed28a03266772c0bad81cc1f6f117041c91b69af14b11a23e62574bcaf0c1`. The B training reference PID was 5144598 and the replacement PID was 5296150 in the archived clean-clone run. The first reliability campaign and the rerun on the scored build each recorded 400/400 successes. The first campaign also tested both sides of a cold boot. [Scored-build matrix](evidence/reliability/release-matrix/summary.md) · [Manifest](evidence/judge/manifest.json) · [Raw judge evidence](evidence/judge/) · [Reliability matrix](evidence/reliability/matrix/summary.md) · [Cold repeat](evidence/reliability/cold-exhibit.log)

### When a read arrives one edge too early

Revision C uses the same interface but requires two edges after ARM before a sample is available. After one BLUE edge, the old B table returns BLUE immediately. Both the C reference and its learned replacement return `EAGAIN`, stay armed, then deliver GOLD after the next edge. The probe checks both reads and readiness after each operation. [B replies](evidence/phase4/one-edge.stdout) · [C reference](evidence/phase4/two-edge.stdout) · [C replacement](evidence/phase4/qualified-table.stdout)

| Phase 4 QNX measurement | A | B | C |
|---|---:|---:|---:|
| Learned states | 4 | 4 | 5 |
| Training queries / operations | 212 / 2,014 | 212 / 2,014 | 238 / 2,166 |
| Active training time | 3.997 s | 3.977 s | 4.102 s |
| Active / fixed exact on 262 workflows | 262 / 262 | 262 / 262 | 262 / 0 |

At 2,166 operations, C's fixed-order data did not support a complete table. It abstained on all 262 cases. The active candidate appeared at operation 485. These are three measured fixtures, not a general scaling law. [C scoring counts](evidence/phase4/C.comparison.json) · [Training trace](evidence/phase4/C.training) · [Phase 4 manifest](evidence/phase4/manifest.json) · [Current film manifest](demo/manifest.json)

## QNX technologies

- `mkqnximage` produces the QEMU image. `qcc -Vgcc_ntox86_64` cross-compiles both managers, the probe and the acquisition client. [Build guide](docs/BUILD.md)
- The stock targets are QNX's own `devc-ser8250`, `devc-pty` and `pipe` managers, driven through `openpty`, `mkfifo`, raw `termios`, `FIONREAD`, nonblocking `read`, `poll` and `tcflush`, which reaches a manager as the `DCMD_CHR_TCFLUSH` devctl. The learned double for each of the three services is a resource manager with native open, read, write, devctl and notify handlers. Each handler takes exactly one edge of the learned table. [Table server](guest/pty_table.c) · [FIFO worker](guest/fifo_pair.c)
- Both single-threaded resource managers use `resmgr_attach`, native read/devctl handlers and `iofunc_notify`. A transition to readable calls `iofunc_notify_trigger`. The waiter test observes positive registration and a sleeping thread with `pidin` before another process sends the edge. Muting the trigger leaves the sender's readiness snapshot at 1 while the five-second poll expires. [QNX handlers](guest/server.c) · [Muted waiter log](evidence/judge/ref-mute.manager)

## Limitations

- The learner starts empty for each revision. It learns transitions, replies and readiness within a supplied ABI. The experiment supplies the two possible four-byte tokens, one slot, one reader, five inputs, deterministic rewind and QNX wakeup implementation. The fixed suite checks finite behavior. A rare, unobserved state can escape it. Training caps are eight states, 1,000 queries, 32 symbols per word and 120 seconds.
- The stock-service contract covers one nonblocking reader, the bytes A and B, at most two queued bytes, fresh opens and words of up to 32 operations. Terminal output, line discipline, blocking wakeups and timing are outside it. The clients and workloads are our own. A learned machine is exact only for what its queries could reach.
- The evidence covers bounded functional behavior and two native wake orderings on QEMU. Physical serial hardware (the UART is emulated by QEMU), real-time deadlines, multiple readers and continuity of existing descriptors across a swap remain outside the experiment. The reset fault is deliberately injected. Its detection illustrates an offline CI use case for a shared bench.

Follow the [hands-on QNX codelab](docs/CODELAB.md) to publish a device path, inspect the actual replies, and swap managers manually. Original project source is available under the [MIT License](LICENSE).
