# Nine questions about Device Understudy

The narrated film shows the live QNX 8.0 judge learning the stock `devc-pty`, diffing a FIFO stand-in and running the release gate. An earlier SSH transcript from December 4 records the bench-instrument swap with process IDs, both client hashes and the muted waiter. [Film](../demo/device-understudy.mp4) · [Judge transcript](../demo/terminal.txt) · [Gate transcript](../demo/gate-terminal.txt) · [Earlier guest terminal](../demo/guest-terminal.txt)

### 1. Could an exact transcript replay do the same thing?

Try a sequence that starts in familiar states but was never queried during training. A recording can return an observed prefix. The table can follow one transition per input, even in a new combination. For B, 149 of 262 scoring words were unseen even as prefixes. The learned table matched the complete guest reply sequence on all 149. A prefix lookup has nothing recorded for those 149. The unchanged client also reopens a running QNX endpoint and makes real calls. [Scoring counts](../evidence/judge/B.comparison.json) · [Scoring suite](../host/oracle.py)

### 2. What did you supply, and what did the device teach you?

We supplied the five inputs, two possible payloads, allowed reply format, a lab-only power-on rewind and QNX I/O handlers. The learner chooses call sequences and infers how many distinguishable states it sees, where each input leads, which bytes or error it returns, and whether a sample is then readable. For instance, two B histories both look readable until READ returns different bytes. The exported transitions drive the replacement. Native wakeup delivery is implemented in C. [Observation table](../host/learner.py) · [Observed B split](../evidence/judge/B.training) · [Table interpreter](../guest/table_server.c)

### 3. Why use a QNX resource manager?

A client linked to a host mock bypasses the pathname, descriptors and kernel notification path that an integration test needs. Here QNX routes the original client's devctl, read and poll calls to the process attached at `/dev/understudy0`. The harness retires the reference, verifies that its pathname disappears and starts the pinned table server. A new open reaches that process. Existing descriptors cannot migrate. [Resource manager](../guest/server.c) · [Reference PID](../evidence/phase4/B.manager) · [Replacement PID](../evidence/phase4/replacement.manager)

### 4. What makes the firmware change “blind” if you authored it?

Blind describes the learner's access. We authored all three simulated instruments and the client. The deployed learner starts empty for each revision and sees only probe replies. The host hashes its sources and reads back the deployed binaries before the first training query. A keeps the first coalesced token, B keeps the latest, and C requires two edges before it becomes readable. The client, probe and table interpreter are identical across revisions within the run. That is why we also learned two services we did not write: QNX's stock `devc-pty` and a FIFO from the stock `pipe` manager. Each learned double matched 8/8 held-out workflows against its stock service, and the diff between them found a real behavioral gap (question 9). Physical instruments remain future validation. [Fixture](../guest/ref_device.c) · [Manifest](../evidence/phase4/manifest.json)

### 5. Does the replacement actually wake a blocked reader?

The supervisor waits for positive notification registration, finds that waiter's PID in QNX's `SIGWAITINFO` state, then sends the edge from another process. The reference and the table wake the waiter. Muting the trigger leaves the sender's zero-timeout poll readable, but the waiting process times out after five seconds. A separate A/B campaign tested 50 trials per revision, manager and edge ordering, 400/400 total. This establishes functional ordering on that QEMU build. It does not establish bounded interrupt or scheduling latency. [Muted waiter](../evidence/phase4/ref-mute.manager) · [Waiter result](../evidence/phase4/ref-mute.stdout) · [Raw reliability cells](../evidence/reliability/release-matrix/)

### 6. What happens when there is more state, timing or nondeterminism?

C adds a hidden partially qualified acquisition. After one edge a read returns EAGAIN. The next edge makes GOLD readable. The learner went from four states and 2,014 operations on B to five and 2,166 on C. Its replacement reproduced the reference's sequence on QNX. The interface has no clock or independent reader identities. A later timer, larger payload, conflicting read order or an untried history could change the result. Observed contradictions or resource limits yield an inconclusive run. The caps are eight states, 1,000 queries, 32 symbols per word and 120 seconds. [C trace](../evidence/phase4/C.training) · [Reference replies](../evidence/phase4/two-edge.stdout) · [Replacement replies](../evidence/phase4/qualified-table.stdout)

### 7. Is the active learner more efficient, and what does 262/262 prove?

On B, both schedules spent 2,014 input symbols. The active candidate appeared at 334, and the fixed-order prefix data first supported reconstruction at 830. Each matched all 262 scored words. On C, both spent 2,166 symbols. The active fit appeared at 485 and matched all 262. The fixed data did not support a complete candidate, so it abstained on all 262. Rewinds cost one per query and are reported separately. The corpus covers 156 exhaustive short words, 100 seeded longer words and six directed workflows. Only the unseen subset is held out from training prefixes. These measurements depend on the fixtures, query order and finite corpus. [B comparison](../evidence/phase4/B.comparison.json) · [C comparison](../evidence/phase4/C.comparison.json)

### 8. When would a QNX developer use this in CI?

When a resettable bench is available, collect observations and pin the table for that revision. While another team has the bench, run the acquisition binary against the table and check its bytes, reset behavior and blocking poll on QNX. In the demo an old table passes the client's basic success checks yet returns the wrong four bytes. A separately injected stale RESET does make the client exit 1. A new instrument needs an adapter for its controls, supported replies and repeatable rewind. Bench time saved, production suitability and safety or timing guarantees have not been measured. [Client contract](../guest/client.c) · [Stale RESET result](../evidence/phase4/stale-client.stdout) · [Build and replay](BUILD.md)

### 9. Does it work on code you did not write?

Yes, within a stated contract. One adapter of five operations (write A or B, one-byte read, `tcflush`, fresh reopen) learned seven-state machines from two QNX 8.0 services that ship with the OS. On `devc-pty`, `tcflush` returns every state to empty. On a FIFO from the stock `pipe` manager it fails with `ENOTTY` and the queue stays. `python3 -m host.conform` searches the pair of machines breadth-first. It found the shortest disagreement (`tcflush`) and the shortest one that changes the delivered bytes (write A, `tcflush`, read). Both were replayed twice on the live services, and every learned prediction held. `devc-pty` learned again from scratch matched its approved pin. The contract covers one nonblocking reader, the bytes A and B, at most two queued bytes and fresh opens. Terminal output, line discipline and timing are outside it. The consumer program is our own. [Conformance capture](../evidence/conform/) · [Stock contract](STOCK_PTY.md) · [Diff](../host/conform.py)
