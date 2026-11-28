# Device Understudy

**Run an unchanged QNX acquisition client after its instrument goes offline.** Device Understudy learns a small device from calls to its public bench interface, exports a transition table, and serves the same `/dev/understudy0` pathname from a QNX resource manager. On this simulated firmware change, the old table returns BLUE and exits successfully. Comparing the bytes with revision B exposes the regression. The newly learned replacement returns GOLD.

Watch the [113.5-second captioned terminal demo](demo/device-understudy.mp4) or read its [transcript](demo/terminal.txt).

## 60-second quickstart

From the checkout on Linux or WSL Ubuntu, with the licensed SDP and Gate 1 image prepared, run the judge as the image owner. The recorded clean-checkout run took 81.3 seconds on an already booted guest. The command also starts a stopped guest. [First-time SDK and image setup](docs/BUILD.md)

```bash
python3 -m host.understudy judge --guest
```

Look for `REGRESSION`, the replacement's `sample=GOLD exit=0`, and `ref-mute ... waiter=TIMEOUT post-edge-POLLIN=1`. The terminal prints a verdict and the path to a fresh manifest. Run `bash scripts/stop_guest.sh` when finished. For a standard-library-only rehearsal on any Python 3.10+ host, run `python -m host.understudy judge`. For the tests, run `python -m unittest discover -s tests -v`.

## What runs where

```text
Ubuntu / WSL                            QNX 8.0 x86-64 guest (1 GiB, TCG)
qcc -- build four ELFs ----------SSH--> ref_device, table_server, client, probe
learner --- words / replies -----SSH--> persistent probe -- devctl/read/poll --+
   |                                                                         |
   +-- pinned transition table --> table_server                              v
                                      attaches after ref exits       /dev/understudy0
unchanged client on QNX --------------------------------------------- fresh open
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

## QNX technologies and scope

- `mkqnximage` produces the QEMU image. `qcc -Vgcc_ntox86_64` cross-compiles both managers, the probe and the acquisition client. [Build guide](docs/BUILD.md)
- Both single-threaded resource managers use `resmgr_attach`, native read/devctl handlers and `iofunc_notify`. A transition to readable calls `iofunc_notify_trigger`. The waiter test observes positive registration and a sleeping thread with `pidin` before another process sends the edge. Muting the trigger leaves the sender's readiness snapshot at 1 while the five-second poll expires. [QNX handlers](guest/server.c) · [Muted waiter log](evidence/judge/ref-mute.manager)
- This is a team-authored blind simulated firmware change. Each revision starts with empty learner state. The probe supplies the observations, and host-source and deployed-binary hashes are recorded before querying A or B. The fixture has one slot, one reader, five input symbols, two four-byte tokens and deterministic rewind. Training caps are eight states, 1,000 queries, 32 symbols per word and 120 seconds.
- The evidence covers bounded functional behavior and two native wake orderings on QEMU. Physical hardware, real-time deadlines, multiple readers and continuity of existing descriptors across a swap remain outside the experiment. The reset fault is deliberately injected. Its detection illustrates an offline CI use case for a shared bench.

Follow the [hands-on QNX codelab](docs/CODELAB.md) to publish a device path, inspect the actual replies, and swap managers manually. Original project source is available under the [MIT License](LICENSE).
