# Check a candidate before release

Run from the repository root. Keep the approved table and its payload SHA-256 under separate release control. The value below is the published Phase 4 revision A pin. A valid checksum inside a newly generated candidate table cannot authorize that table.

```bash
approved=(--approved evidence/phase4/A.table
          --pin b929f2305aaf3f769511ddcb5581228c12b6bef5e5537b135f04fb6390258125)
python3 -m host.understudy check "${approved[@]}" --candidate sim:A
python3 -m host.understudy check "${approved[@]}" --candidate sim:B --witness B.json
python3 -m host.understudy replay "${approved[@]}" --candidate sim:B --witness B.json
```

| Exit | CI decision |
|---|---|
| 0 | The candidate matched the bounded check, or matched the approved behavior on the replayed word. |
| 1 | A fresh rewind reproduced a difference. Check prints the expected and actual outputs and creates a JSON witness. Replay returns 1 when it reproduces that same failure. |
| 2 | Inconclusive. Examples include a bad pin, unavailable endpoint, unsupported reply, timeout, exhausted budget, contradictory observations, or a replay that now fails differently. |

**Live QNX.** Use Linux/WSL, the configured SSH connection and a guest with the candidate already attached. The checker requires exclusive access to its state and issues the lab REWIND. Supply the absolute guest path to the new probe. The SSH wrapper and SDK setup are described in the [build guide](BUILD.md).

```bash
source "${SDP:-$HOME/qnx800}/qnxsdp-env.sh"
bash scripts/boot_guest.sh
deploy=$(bash scripts/deploy.sh)
target=(--candidate /dev/understudy0 --probe "$deploy/probe")
python3 -m host.understudy check "${approved[@]}" "${target[@]}" --witness live.json
# If check returned 1, leave the candidate attached for replay.
python3 -m host.understudy replay "${approved[@]}" "${target[@]}" --witness live.json
```

For a self-contained A/B/C/muted fixture run, use `bash scripts/check_fixtures.sh "$(mktemp -d)"`. It starts and retires only its own fixtures. Each underlying check returns its release status. The harness succeeds when it observes all the expected statuses. Use the direct check command in a release job. The [Actions example](ci-example.yml) assumes a prepared runner and is disabled.

**Scope of a green.** Check cold-learns within 8 states, 1,000 learning queries, 32 symbols per word and a 120-second check deadline. It compares the two models by breadth-first traversal of reachable state pairs, checks the training observations and measures the frozen 262-word suite on the endpoint. A difference triggers a search over all shorter five-symbol words, using recorded candidate prefixes or fresh queries (up to 1,000 extra). Check reruns the selected failing prefix from rewind. Equal-length witnesses can tie. Green covers the observations and fitted models. An unobserved state can still differ.

On a live guest there is also one separately supplied notification obligation for `ARM EDGE_BLUE`. From empty, arm an input event, send the edge, take the readiness snapshot, and inspect the blocked signal's pending bit. The contract requires delivery by that snapshot if the approved table predicts a rising edge. Each native trial uses a fresh process. A missing pending bit can reproduce while POLLIN is 1, without a transport timeout. This tests one notification ordering. The simulator exercises only the five-symbol synchronous contract. The longer sleeping-waiter test remains in the native judge. [QNX ionotify](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/i/ionotify.html)

**Recorded outcomes.** A/A and B/B matched. Against A, B returned GOLD where BLUE was expected on the fourth operation, C stayed unreadable on the second, and muted A had no pending notification despite readable data. Each red witness replayed on its named guest candidate. The missing-device run returned 2. Witness files are created only for confirmed differences and use a fresh name when omitted. [Release logs and witnesses](../evidence/check/)
